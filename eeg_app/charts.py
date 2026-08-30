"""
دوال بناء الرسوم البيانية (Plotly) وبطاقات المقاييس (HTML) — منفصلة عن app.py
حتى يمكن استيرادها واختبارها دون تشغيل واجهة Streamlit كاملة.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from data_processing import BANDS, BAND_LABELS_AR, BAND_COLORS, BandResult


def fmt_num(v, digits=3):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    return f"{v:.{digits}f}"


def render_metric_card(band: str, result: BandResult) -> str:
    color = BAND_COLORS.get(band, "#6366f1")
    label = BAND_LABELS_AR.get(band, band)
    delta = result.delta_pct
    delta_class = "delta-up" if (delta == delta and delta >= 0) else "delta-down"
    arrow = "▲" if (delta == delta and delta >= 0) else "▼"
    badge_class = "badge-sig" if result.significant else "badge-nosig"
    badge_text = "دال إحصائياً (p < 0.05)" if result.significant else "غير دال إحصائياً"

    return f"""
    <div class="metric-card">
        <div class="band-name"><span style="width:12px;height:12px;border-radius:50%;background:{color};display:inline-block;"></span>{label}</div>
        <div class="metric-row"><span>Control</span><b>{fmt_num(result.control_mean)}</b></div>
        <div class="metric-row"><span>Intention</span><b>{fmt_num(result.intention_mean)}</b></div>
        <div class="metric-row"><span>Δ %</span><b class="{delta_class}">{arrow} {fmt_num(abs(delta),1) if delta==delta else '—'}%</b></div>
        <div class="metric-row"><span>p-value</span><b>{fmt_num(result.p_value,4)}</b></div>
        <span class="badge {badge_class}">{badge_text}</span>
    </div>
    """


def build_timeseries_figure(data_df: pd.DataFrame, control_range, intention_range) -> go.Figure:
    fig = make_subplots(
        rows=len(BANDS), cols=1, shared_xaxes=True, vertical_spacing=0.02,
        subplot_titles=[BAND_LABELS_AR[b] for b in BANDS],
    )
    for i, band in enumerate(BANDS, start=1):
        col = f"{band}_mean"
        if col not in data_df.columns:
            continue
        fig.add_trace(
            go.Scatter(
                x=data_df["t_sec"], y=data_df[col],
                mode="lines", name=BAND_LABELS_AR[band],
                line=dict(color=BAND_COLORS[band], width=1.6),
                showlegend=False,
            ),
            row=i, col=1,
        )
        fig.add_vrect(
            x0=control_range[0], x1=control_range[1],
            fillcolor="#60a5fa", opacity=0.12, line_width=0, row=i, col=1,
        )
        fig.add_vrect(
            x0=intention_range[0], x1=intention_range[1],
            fillcolor="#a78bfa", opacity=0.14, line_width=0, row=i, col=1,
        )

    fig.update_layout(
        height=190 * len(BANDS),
        template="plotly_dark",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Cairo, Tajawal, sans-serif", color="#c7cfe6"),
        margin=dict(l=10, r=10, t=40, b=10),
    )
    fig.update_xaxes(title_text="الزمن منذ بداية الجلسة (ثانية)", row=len(BANDS), col=1)
    return fig


def build_comparison_bar(results: list[BandResult]) -> go.Figure:
    bands = [r.band for r in results]
    control_vals = [r.control_mean for r in results]
    intention_vals = [r.intention_mean for r in results]
    labels = [BAND_LABELS_AR[b] for b in bands]

    fig = go.Figure()
    fig.add_trace(go.Bar(x=labels, y=control_vals, name="Control", marker_color="#60a5fa"))
    fig.add_trace(go.Bar(x=labels, y=intention_vals, name="Intention", marker_color="#a78bfa"))
    fig.update_layout(
        barmode="group",
        template="plotly_dark",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Cairo, Tajawal, sans-serif", color="#c7cfe6"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5),
        margin=dict(l=10, r=10, t=40, b=10),
        height=420,
    )
    return fig
