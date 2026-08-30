"""
تطبيق تفاعلي لتحليل بيانات موجات الدماغ (EEG) من جهاز Muse 2 عبر Mind Monitor.
Streamlit + Plotly + SciPy
"""

import glob
import shutil
import tempfile
import os
from datetime import datetime

import streamlit as st

from data_processing import (
    BANDS,
    load_mind_monitor_csv,
    filter_by_hsi,
    remove_muscle_artifacts,
    add_band_row_means,
    slice_block,
    compute_band_statistics,
)
from interpretation import interpret_results
from pdf_report import build_pdf
from charts import build_timeseries_figure, build_comparison_bar, render_metric_card


def ensure_browser_for_chart_export() -> bool:
    """
    يحاول تجهيز متصفح Chrome/Chromium محلي كي تستطيع مكتبة kaleido تصدير
    الرسوم البيانية كصور PNG لتضمينها داخل تقرير PDF. يبحث في المسارات
    الشائعة (بما فيها متصفح Playwright إن وُجد) قبل أن يستسلم بهدوء.
    يعيد True إن وجد متصفحاً صالحاً، وإلا False (وعندها يُبنى التقرير بدون الرسم).
    """
    if os.environ.get("BROWSER_PATH"):
        return True

    candidates = [
        shutil.which("google-chrome"),
        shutil.which("google-chrome-stable"),
        shutil.which("chromium"),
        shutil.which("chromium-browser"),
        "/opt/pw-browsers/chromium",
    ]
    candidates += glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome")

    for path in candidates:
        if path and os.path.exists(path):
            os.environ["BROWSER_PATH"] = path
            return True
    return False

# ============================================================
#  إعداد الصفحة
# ============================================================
st.set_page_config(
    page_title="محلل موجات الدماغ | Mind Monitor",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;900&family=Tajawal:wght@400;500;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Cairo', 'Tajawal', sans-serif !important;
}

/* --------- اتجاه من اليمين لليسار --------- */
[data-testid="stAppViewContainer"], [data-testid="stSidebar"], .main {
    direction: rtl;
}
[data-testid="stSidebar"] * , .main * {
    text-align: right;
}
[data-testid="stMetricValue"], .stPlotlyChart, code, pre {
    direction: ltr;
}
/* أشرطة التمرير (الوقت والقيم الرقمية) تبقى LTR لتطابق محور الزمن في الرسم البياني */
[data-testid="stSlider"] { direction: ltr; }
[data-testid="stSlider"] label { direction: rtl; text-align: right; }
div[data-testid="stMarkdownContainer"] p { text-align: right; }

/* --------- خلفية داكنة بطابع علمي --------- */
[data-testid="stAppViewContainer"] {
    background: radial-gradient(circle at 15% 0%, #131a2b 0%, #0a0e17 45%, #070a10 100%);
    color: #e7ecf5;
}
[data-testid="stHeader"] { background: rgba(0,0,0,0); }
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0f1526 0%, #0a0e17 100%);
    border-left: 1px solid rgba(120,140,255,0.12);
}
[data-testid="stSidebar"] label, [data-testid="stSidebar"] p, [data-testid="stSidebar"] span {
    color: #c7cfe6 !important;
}

/* --------- عنوان رئيسي --------- */
.app-hero {
    background: linear-gradient(120deg, rgba(99,102,241,0.18), rgba(34,211,238,0.10));
    border: 1px solid rgba(129,140,248,0.25);
    border-radius: 18px;
    padding: 22px 28px;
    margin-bottom: 18px;
}
.app-hero h1 {
    font-size: 1.9rem;
    margin: 0 0 6px 0;
    background: linear-gradient(90deg, #a5b4fc, #67e8f9);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
}
.app-hero p { color: #9aa4c3; margin: 0; font-size: 0.95rem; }

/* --------- بطاقات المقاييس --------- */
.metric-card {
    background: linear-gradient(160deg, rgba(255,255,255,0.05), rgba(255,255,255,0.015));
    border: 1px solid rgba(148,163,255,0.18);
    border-radius: 16px;
    padding: 16px 18px;
    margin-bottom: 10px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.25);
    height: 100%;
}
.metric-card .band-name {
    font-weight: 700; font-size: 1.05rem; margin-bottom: 10px; display:flex; align-items:center; gap:8px;
}
.metric-row { display:flex; justify-content:space-between; font-size:0.85rem; color:#9aa4c3; margin:3px 0; direction: ltr; text-align: left;}
.metric-row b { color:#e7ecf5; font-size:0.95rem; }
.badge {
    display:inline-block; padding:3px 10px; border-radius:999px; font-size:0.78rem; font-weight:700; margin-top:8px;
}
.badge-sig { background: rgba(16,185,129,0.18); color:#34d399; border:1px solid rgba(52,211,153,0.4);}
.badge-nosig { background: rgba(148,163,184,0.12); color:#94a3b8; border:1px solid rgba(148,163,184,0.3);}
.delta-up { color:#34d399; font-weight:700; }
.delta-down { color:#f87171; font-weight:700; }

.section-card {
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(148,163,255,0.12);
    border-radius: 16px;
    padding: 20px 22px;
    margin: 14px 0;
}
.note-item {
    border-right: 3px solid #6366f1;
    padding: 8px 14px;
    margin-bottom: 10px;
    background: rgba(99,102,241,0.06);
    border-radius: 8px;
    line-height: 1.9;
}
.caveat-box {
    border: 1px dashed rgba(245,197,66,0.5);
    background: rgba(245,197,66,0.06);
    color: #f5d78a;
    border-radius: 10px;
    padding: 12px 16px;
    font-size: 0.88rem;
    line-height: 1.9;
    margin-top: 10px;
}

/* أزرار */
.stButton>button, .stDownloadButton>button {
    background: linear-gradient(90deg,#6366f1,#22d3ee);
    color: white; border: none; border-radius: 10px; font-weight: 700;
    padding: 0.6rem 1.2rem;
}
.stButton>button:hover, .stDownloadButton>button:hover { opacity: 0.9; color:white; }

hr { border-color: rgba(148,163,255,0.15); }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ============================================================
#  الشريط الجانبي — لوحة التحكم
# ============================================================
with st.sidebar:
    st.markdown("### ⚙️ لوحة التحكم")
    uploaded_file = st.file_uploader("📂 ارفع ملف CSV من Mind Monitor", type=["csv"])

    st.markdown("---")
    st.markdown("#### 🧹 تنظيف البيانات")
    hsi_threshold = st.slider(
        "الحد الأقصى المسموح لجودة الاتصال (HSI)",
        min_value=1.0, max_value=4.0, value=2.0, step=1.0,
        help="مقياس Muse: 1 ممتاز، 2 متوسط، 4 ضعيف/غير متصل. أي قيمة أعلى من الحد المختار تُستبعد.",
    )
    remove_artifacts = st.checkbox("إزالة تداخل الرمش وشد الفك تلقائياً", value=True)
    artifact_window = st.slider(
        "نافذة الاستبعاد حول كل حدث (ثانية)",
        min_value=0.1, max_value=2.0, value=0.5, step=0.1,
        disabled=not remove_artifacts,
    )

    st.markdown("---")
    st.markdown("#### 📈 مستوى الدلالة الإحصائية")
    alpha_level = st.slider("α (alpha)", 0.01, 0.10, 0.05, 0.01)

st.markdown(
    """
    <div class="app-hero">
        <h1>🧠 محلل موجات الدماغ — Muse 2 · Mind Monitor</h1>
        <p>تحليل تفاعلي لموجات EEG بين فترة التحكم وفترة النية، مع اختبار دلالة إحصائية وتفسير تلقائي للنتائج.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if uploaded_file is None:
    st.info("👋 ابدأ برفع ملف CSV مُصدَّر من تطبيق Mind Monitor عبر اللوحة الجانبية.")
    st.markdown(
        """
        <div class="section-card">
        <b>خطوات سريعة:</b><br><br>
        1) افتح تطبيق Mind Monitor على هاتفك وسجّل جلسة مع جهاز Muse 2.<br>
        2) صدّر الجلسة كملف CSV وشاركه لهذا الجهاز.<br>
        3) ارفع الملف من اللوحة الجانبية على اليمين.<br>
        4) حدد فترة التحكم وفترة النية على الشريط الزمني الذي سيظهر.<br>
        5) راجع النتائج، الرسوم البيانية، والتفسير التلقائي، ثم نزّل تقرير PDF.
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.stop()

# ============================================================
#  تحميل ومعالجة البيانات
# ============================================================
try:
    load_result = load_mind_monitor_csv(uploaded_file)
except Exception as e:
    st.error(f"⚠️ تعذّرت قراءة الملف: {e}")
    st.stop()

for w in load_result.warnings:
    st.warning(w)

hsi_filtered_df, hsi_info = filter_by_hsi(load_result.data_df, hsi_threshold=hsi_threshold)

if remove_artifacts:
    clean_df, artifact_info = remove_muscle_artifacts(
        hsi_filtered_df, load_result.markers_df, window_sec=artifact_window
    )
else:
    clean_df, artifact_info = hsi_filtered_df.copy(), {"artifact_events": 0, "removed_rows": 0}

clean_df = add_band_row_means(clean_df)
clean_df = clean_df.sort_values("t_sec").reset_index(drop=True)

if len(clean_df) < 4:
    st.error("⚠️ عدد القراءات المتبقية بعد التصفية قليل جداً لإجراء تحليل موثوق. حاول تخفيف شروط التصفية.")
    st.stop()

session_duration = float(clean_df["t_sec"].max())

# ---- ملخص التصفية ----
c1, c2, c3, c4 = st.columns(4)
c1.metric("📄 إجمالي القراءات", f"{hsi_info['total_rows']:,}")
c2.metric("🔌 مستبعدة (اتصال ضعيف)", f"{hsi_info['removed_rows']:,}")
c3.metric("😖 مستبعدة (تداخل عضلي)", f"{artifact_info['removed_rows']:,}")
c4.metric("✅ القراءات النظيفة", f"{len(clean_df):,}")

st.markdown("---")

# ============================================================
#  تحديد فترتي التحكم والنية
# ============================================================
st.markdown("#### 🕒 تحديد فترة التحكم (Control) وفترة النية (Intention)")

default_control = (0.0, round(session_duration * 0.45, 1))
default_intention = (round(session_duration * 0.55, 1), round(session_duration, 1))

col_a, col_b = st.columns(2)
with col_a:
    control_range = st.slider(
        "🟦 فترة التحكم (بالثواني منذ بداية الجلسة)",
        min_value=0.0, max_value=round(session_duration, 1),
        value=default_control, step=0.5,
    )
with col_b:
    intention_range = st.slider(
        "🟪 فترة النية (بالثواني منذ بداية الجلسة)",
        min_value=0.0, max_value=round(session_duration, 1),
        value=default_intention, step=0.5,
    )

control_df = slice_block(clean_df, *control_range)
intention_df = slice_block(clean_df, *intention_range)

if len(control_df) < 2 or len(intention_df) < 2:
    st.warning("⚠️ إحدى الفترتين تحتوي على عدد قراءات قليل جداً — وسّع نطاق التحديد للحصول على نتائج موثوقة.")

results = compute_band_statistics(control_df, intention_df, alpha=alpha_level)

# ============================================================
#  بطاقات المقاييس
# ============================================================
st.markdown("#### 📊 متوسطات الموجات")
cols = st.columns(len(results)) if results else []
for c, r in zip(cols, results):
    with c:
        st.markdown(render_metric_card(r.band, r), unsafe_allow_html=True)

# ============================================================
#  التبويبات: رسوم بيانية / مقارنة / بيانات خام / تفسير
# ============================================================
tab_ts, tab_cmp, tab_data, tab_interp = st.tabs(
    ["📈 الرسم الزمني", "📊 مقارنة الفترتين", "🧾 البيانات", "🧠 التفسير التلقائي"]
)

with tab_ts:
    st.plotly_chart(build_timeseries_figure(clean_df, control_range, intention_range), use_container_width=True)

with tab_cmp:
    st.plotly_chart(build_comparison_bar(results), use_container_width=True)

with tab_data:
    st.markdown("**عينة من البيانات بعد التصفية:**")
    show_cols = ["TimeStamp", "t_sec"] + [f"{b}_mean" for b in BANDS]
    show_cols = [c for c in show_cols if c in clean_df.columns]
    st.dataframe(clean_df[show_cols].head(200), use_container_width=True, height=350)

interpretation = interpret_results(results)

with tab_interp:
    st.markdown(f'<div class="section-card">{interpretation["summary"]}</div>', unsafe_allow_html=True)
    for note in interpretation["band_notes"]:
        st.markdown(f'<div class="note-item">{note}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="caveat-box">{interpretation["caveat"]}</div>', unsafe_allow_html=True)

st.markdown("---")

# ============================================================
#  تقرير PDF
# ============================================================
st.markdown("#### 📥 تنزيل تقرير PDF")

if st.button("🧾 توليد تقرير PDF"):
    with st.spinner("جاري إنشاء التقرير..."):
        chart_fig = build_timeseries_figure(clean_df, control_range, intention_range)
        chart_path = None
        if ensure_browser_for_chart_export():
            try:
                tmp_dir = tempfile.mkdtemp()
                chart_path = os.path.join(tmp_dir, "chart.png")
                chart_fig.update_layout(template="plotly_white", paper_bgcolor="white", plot_bgcolor="white")
                chart_fig.write_image(chart_path, width=1400, height=190 * len(BANDS), scale=2)
            except Exception as e:
                st.warning(f"تعذّر إنشاء صورة الرسم البياني داخل التقرير ({e}) — سيتم إنشاء التقرير بدونها.")
                chart_path = None
        else:
            st.info(
                "ℹ️ لم يتم العثور على متصفح Chrome/Chromium مثبّت على هذا الجهاز، لذا سيُنشأ "
                "التقرير بدون تضمين صورة الرسم البياني. راجع دليل النشر (README) لتفعيل هذه الميزة."
            )

        session_meta = {
            "start": load_result.start_time.strftime("%Y-%m-%d %H:%M:%S"),
            "end": load_result.end_time.strftime("%Y-%m-%d %H:%M:%S"),
            "hsi_threshold": f"{hsi_threshold:.0f}",
            "artifact_window": f"{artifact_window:.1f}s" if remove_artifacts else "معطّل",
            "control_range": f"{control_range[0]:.1f}s → {control_range[1]:.1f}s",
            "intention_range": f"{intention_range[0]:.1f}s → {intention_range[1]:.1f}s",
            "sample_counts": f"{len(control_df)} / {len(intention_df)}",
        }

        pdf_bytes = build_pdf(
            session_meta=session_meta,
            results=results,
            interpretation=interpretation,
            chart_image_path=chart_path,
        )

    st.success("✅ تم إنشاء التقرير بنجاح.")
    st.download_button(
        "⬇️ تنزيل التقرير (PDF)",
        data=pdf_bytes,
        file_name=f"eeg_report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf",
        mime="application/pdf",
    )
