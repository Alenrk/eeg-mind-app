"""
وحدة معالجة بيانات EEG الصادرة من جهاز Muse 2 عبر تطبيق Mind Monitor.

تشمل:
    - قراءة وتنظيف ملف CSV
    - تصفية الإشارة الضعيفة (HSI)
    - إزالة التداخلات العضلية (رمش العين / شد الفك)
    - حساب متوسطات موجات الدماغ لكل فترة
    - اختبار t-test بين فترتي التحكم والنية
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from scipy import stats

BANDS = ["Delta", "Theta", "Alpha", "Beta", "Gamma"]
ELECTRODES = ["TP9", "AF7", "AF8", "TP10"]
HSI_COLS = [f"HSI_{e}" for e in ELECTRODES]

BAND_LABELS_AR = {
    "Delta": "دلتا (Delta)",
    "Theta": "ثيتا (Theta)",
    "Alpha": "ألفا (Alpha)",
    "Beta": "بيتا (Beta)",
    "Gamma": "غاما (Gamma)",
}

BAND_COLORS = {
    "Delta": "#8b5cf6",
    "Theta": "#22d3ee",
    "Alpha": "#34d399",
    "Beta": "#f59e0b",
    "Gamma": "#f43f5e",
}


@dataclass
class LoadResult:
    raw_df: pd.DataFrame          # كل الصفوف كما وردت من الملف
    data_df: pd.DataFrame         # صفوف بيانات EEG فقط (بدون صفوف الأحداث الفارغة)
    markers_df: pd.DataFrame      # صفوف الأحداث (رمش / شد فك / أخرى)
    start_time: pd.Timestamp = None
    end_time: pd.Timestamp = None
    warnings: list = field(default_factory=list)


def load_mind_monitor_csv(file) -> LoadResult:
    """يقرأ ملف Mind Monitor CSV الخام ويحضّره للتحليل."""
    df = pd.read_csv(file)

    warnings = []
    required_cols = [f"{b}_{e}" for b in BANDS for e in ELECTRODES]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        warnings.append(
            "بعض أعمدة موجات الدماغ غير موجودة في الملف: " + ", ".join(missing[:6])
            + (" ..." if len(missing) > 6 else "")
        )

    if "TimeStamp" not in df.columns:
        raise ValueError("الملف لا يحتوي على عمود TimeStamp — تأكد من أنه ملف Mind Monitor صحيح.")

    df["TimeStamp"] = pd.to_datetime(df["TimeStamp"], errors="coerce")
    df = df.dropna(subset=["TimeStamp"]).sort_values("TimeStamp").reset_index(drop=True)

    if len(df) == 0:
        raise ValueError("لم يتم العثور على صفوف صالحة بعد قراءة الأعمدة الزمنية.")

    start_time = df["TimeStamp"].iloc[0]
    end_time = df["TimeStamp"].iloc[-1]
    df["t_sec"] = (df["TimeStamp"] - start_time).dt.total_seconds()

    band_cols_present = [c for c in required_cols if c in df.columns]
    has_band_data = df[band_cols_present].notna().any(axis=1) if band_cols_present else pd.Series(False, index=df.index)

    data_df = df[has_band_data].copy()
    markers_df = df[df["Elements"].notna()].copy() if "Elements" in df.columns else pd.DataFrame(columns=df.columns)

    if len(data_df) == 0:
        raise ValueError("لم يتم العثور على أي قراءات فعلية لموجات الدماغ في الملف.")

    return LoadResult(
        raw_df=df,
        data_df=data_df,
        markers_df=markers_df,
        start_time=start_time,
        end_time=end_time,
        warnings=warnings,
    )


def filter_by_hsi(data_df: pd.DataFrame, hsi_threshold: float = 2.0) -> tuple[pd.DataFrame, dict]:
    """
    يحذف الصفوف التي تكون فيها جودة اتصال أي قطب أسوأ من العتبة المحددة.
    مقياس HSI في Muse: 1 = ممتاز، 2 = متوسط، 4 = ضعيف/غير متصل.
    القيم الأكبر من hsi_threshold تعتبر اتصالاً ضعيفاً ويتم استبعادها.
    """
    present_hsi_cols = [c for c in HSI_COLS if c in data_df.columns]
    stats_info = {"total_rows": len(data_df), "hsi_cols_found": present_hsi_cols}

    if not present_hsi_cols:
        stats_info["removed_rows"] = 0
        stats_info["remaining_rows"] = len(data_df)
        return data_df.copy(), stats_info

    max_hsi = data_df[present_hsi_cols].max(axis=1)
    good_mask = max_hsi <= hsi_threshold
    filtered = data_df[good_mask].copy()

    stats_info["removed_rows"] = int((~good_mask).sum())
    stats_info["remaining_rows"] = int(good_mask.sum())
    return filtered, stats_info


def remove_muscle_artifacts(
    data_df: pd.DataFrame,
    markers_df: pd.DataFrame,
    window_sec: float = 0.5,
    marker_types: tuple[str, ...] = ("blink", "jaw_clench"),
) -> tuple[pd.DataFrame, dict]:
    """
    يستبعد قراءات EEG الواقعة ضمن نافذة زمنية قريبة من أحداث الرمش/شد الفك
    (والتي تُسجَّل في عمود Elements) باعتبارها تداخلاً عضلياً (Muscle Artifact).
    """
    info = {"artifact_events": 0, "removed_rows": 0}

    if markers_df is None or len(markers_df) == 0 or "Elements" not in markers_df.columns:
        info["remaining_rows"] = len(data_df)
        return data_df.copy(), info

    mask_marker = markers_df["Elements"].astype(str).str.contains(
        "|".join(marker_types), case=False, na=False
    )
    artifact_times = markers_df.loc[mask_marker, "t_sec"].to_numpy()
    info["artifact_events"] = int(len(artifact_times))

    if len(artifact_times) == 0 or window_sec <= 0:
        info["remaining_rows"] = len(data_df)
        return data_df.copy(), info

    artifact_times = np.sort(artifact_times)
    data_times = data_df["t_sec"].to_numpy()

    # لكل قراءة EEG، إيجاد أقرب حدث عضلي عبر البحث الثنائي (سريع مع البيانات الكبيرة)
    idx = np.searchsorted(artifact_times, data_times)
    idx_clipped_right = np.clip(idx, 0, len(artifact_times) - 1)
    idx_clipped_left = np.clip(idx - 1, 0, len(artifact_times) - 1)

    dist_right = np.abs(artifact_times[idx_clipped_right] - data_times)
    dist_left = np.abs(artifact_times[idx_clipped_left] - data_times)
    min_dist = np.minimum(dist_right, dist_left)

    clean_mask = min_dist > window_sec
    filtered = data_df[clean_mask].copy()

    info["removed_rows"] = int((~clean_mask).sum())
    info["remaining_rows"] = int(clean_mask.sum())
    return filtered, info


def add_band_row_means(df: pd.DataFrame) -> pd.DataFrame:
    """يضيف عموداً لكل موجة يمثل متوسطها عبر الأقطاب الأربعة لكل صف."""
    df = df.copy()
    for band in BANDS:
        cols = [f"{band}_{e}" for e in ELECTRODES if f"{band}_{e}" in df.columns]
        if cols:
            df[f"{band}_mean"] = df[cols].mean(axis=1)
    return df


def slice_block(df: pd.DataFrame, t_start: float, t_end: float) -> pd.DataFrame:
    """يستخرج الصفوف الواقعة ضمن فترة زمنية محددة (بالثواني منذ بداية الجلسة)."""
    return df[(df["t_sec"] >= t_start) & (df["t_sec"] <= t_end)].copy()


@dataclass
class BandResult:
    band: str
    control_mean: float
    intention_mean: float
    control_std: float
    intention_std: float
    control_n: int
    intention_n: int
    delta_pct: float
    t_stat: float
    p_value: float
    significant: bool


def compute_band_statistics(
    control_df: pd.DataFrame, intention_df: pd.DataFrame, alpha: float = 0.05
) -> list[BandResult]:
    """يحسب متوسطات كل موجة في الفترتين وينفّذ اختبار Welch's t-test بينهما."""
    results = []
    for band in BANDS:
        col = f"{band}_mean"
        if col not in control_df.columns or col not in intention_df.columns:
            continue

        c_vals = control_df[col].dropna().to_numpy()
        i_vals = intention_df[col].dropna().to_numpy()

        if len(c_vals) < 2 or len(i_vals) < 2:
            results.append(
                BandResult(
                    band=band,
                    control_mean=float(np.mean(c_vals)) if len(c_vals) else float("nan"),
                    intention_mean=float(np.mean(i_vals)) if len(i_vals) else float("nan"),
                    control_std=float(np.std(c_vals)) if len(c_vals) else float("nan"),
                    intention_std=float(np.std(i_vals)) if len(i_vals) else float("nan"),
                    control_n=len(c_vals),
                    intention_n=len(i_vals),
                    delta_pct=float("nan"),
                    t_stat=float("nan"),
                    p_value=float("nan"),
                    significant=False,
                )
            )
            continue

        c_mean, i_mean = float(np.mean(c_vals)), float(np.mean(i_vals))
        delta_pct = ((i_mean - c_mean) / abs(c_mean)) * 100 if c_mean != 0 else float("nan")

        t_stat, p_value = stats.ttest_ind(i_vals, c_vals, equal_var=False, nan_policy="omit")

        results.append(
            BandResult(
                band=band,
                control_mean=c_mean,
                intention_mean=i_mean,
                control_std=float(np.std(c_vals)),
                intention_std=float(np.std(i_vals)),
                control_n=len(c_vals),
                intention_n=len(i_vals),
                delta_pct=delta_pct,
                t_stat=float(t_stat),
                p_value=float(p_value),
                significant=bool(p_value < alpha),
            )
        )
    return results
