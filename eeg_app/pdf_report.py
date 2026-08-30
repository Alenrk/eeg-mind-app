"""
مولّد تقرير PDF ملخّص لتحليل موجات الدماغ.
العناوين والنصوص التفسيرية بالعربية (بخط Amiri المُدمج مع تشكيل وترتيب RTL صحيح)،
والبيانات الرقمية والقيم الإحصائية بالإنجليزية (p-value, t-stat, نسب مئوية...).
"""

from __future__ import annotations

import os
from datetime import datetime

import arabic_reshaper
from bidi.algorithm import get_display
from fpdf import FPDF

from data_processing import BandResult, BAND_LABELS_AR

FONT_DIR = os.path.join(os.path.dirname(__file__), "assets", "fonts")
FONT_REGULAR = os.path.join(FONT_DIR, "Amiri-Regular.ttf")
FONT_BOLD = os.path.join(FONT_DIR, "Amiri-Bold.ttf")

INK = (30, 32, 40)
MUTED = (110, 116, 130)
ACCENT = (99, 102, 241)
GOOD = (16, 150, 100)
BAD = (220, 70, 70)
LINE = (225, 227, 233)


def _reshape(text: str) -> str:
    return arabic_reshaper.reshape(str(text))


def _visual(text: str) -> str:
    return get_display(_reshape(text))


class ArabicReportPDF(FPDF):
    def __init__(self):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.add_font("Amiri", "", FONT_REGULAR)
        self.add_font("Amiri", "B", FONT_BOLD)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(16, 16, 16)

    def footer(self):
        self.set_y(-14)
        self.set_font("Amiri", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, _visual(f"صفحة {self.page_no()}"), align="C")

    # ---------- عناصر نصية عربية بترتيب RTL صحيح ----------

    def ar_line(self, text: str, size=12, style="", color=INK, h=7, align="R"):
        self.set_font("Amiri", style, size)
        self.set_text_color(*color)
        self.cell(0, h, _visual(text), align=align, new_x="LMARGIN", new_y="NEXT")

    def ar_paragraph(self, text: str, size=11.5, style="", color=INK, line_h=6.8):
        """يلف فقرة عربية طويلة على عدة أسطر بترتيب RTL سليم."""
        self.set_font("Amiri", style, size)
        self.set_text_color(*color)
        max_w = self.w - self.l_margin - self.r_margin

        shaped_full = _reshape(text)
        words = shaped_full.split(" ")
        lines, current = [], ""
        for w in words:
            trial = (current + " " + w).strip() if current else w
            if self.get_string_width(trial) <= max_w:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = w
        if current:
            lines.append(current)

        for ln in lines:
            self.cell(0, line_h, get_display(ln), align="R", new_x="LMARGIN", new_y="NEXT")

    def section_title(self, text: str):
        self.ln(3)
        self.set_draw_color(*ACCENT)
        self.set_line_width(0.6)
        y = self.get_y()
        self.line(self.l_margin, y + 7.5, self.w - self.r_margin, y + 7.5)
        self.ar_line(text, size=14, style="B", color=ACCENT, h=8)
        self.ln(2)


def _fmt(v: float, digits=3) -> str:
    if v != v:  # NaN
        return "—"
    return f"{v:.{digits}f}"


def build_pdf(
    *,
    session_meta: dict,
    results: list[BandResult],
    interpretation: dict,
    chart_image_path: str | None = None,
) -> bytes:
    pdf = ArabicReportPDF()
    pdf.add_page()

    # ------- العنوان الرئيسي -------
    pdf.set_font("Amiri", "B", 21)
    pdf.set_text_color(*INK)
    pdf.cell(0, 14, _visual("تقرير تحليل موجات الدماغ — Mind Monitor"), align="C")
    pdf.ln(11)
    pdf.set_font("Amiri", "", 10.5)
    pdf.set_text_color(*MUTED)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    pdf.cell(0, 6, _visual(f"تاريخ إنشاء التقرير: {generated_at}"), align="C")
    pdf.ln(10)

    # ------- معلومات الجلسة -------
    pdf.section_title("معلومات الجلسة والفلاتر المستخدمة")
    meta_rows = [
        ("بداية الجلسة", session_meta.get("start", "—")),
        ("نهاية الجلسة", session_meta.get("end", "—")),
        ("عتبة جودة الاتصال (HSI <=)", session_meta.get("hsi_threshold", "—")),
        ("نافذة إزالة التداخل العضلي", session_meta.get("artifact_window", "—")),
        ("فترة التحكم (Control)", session_meta.get("control_range", "—")),
        ("فترة النية (Intention)", session_meta.get("intention_range", "—")),
        ("عدد العينات — التحكم / النية", session_meta.get("sample_counts", "—")),
    ]
    pdf.set_font("Amiri", "", 11)
    for label, value in meta_rows:
        pdf.set_text_color(*MUTED)
        pdf.set_font("Amiri", "", 11)
        pdf.cell(45, 7.2, str(value), align="L")
        pdf.set_text_color(*INK)
        pdf.set_font("Amiri", "B", 11)
        pdf.cell(0, 7.2, _visual(label + " :"), align="R", new_x="LMARGIN", new_y="NEXT")

    # ------- جدول النتائج -------
    pdf.section_title("متوسطات الموجات والدلالة الإحصائية (t-test)")

    columns = [
        "الموجة",
        "متوسط التحكم",
        "متوسط النية",
        "نسبة التغير %",
        "p-value",
        "دال إحصائياً؟",
    ]
    col_widths = [30, 30, 30, 28, 26, 34]
    total_w = sum(col_widths)
    start_x = pdf.l_margin

    # رأس الجدول (نعكس الترتيب ليقرأ من اليمين لليسار)
    pdf.set_x(start_x)
    pdf.set_fill_color(*ACCENT)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Amiri", "B", 10.5)
    for label, w in zip(reversed(columns), reversed(col_widths)):
        pdf.cell(w, 9, _visual(label), align="C", border=0, fill=True)
    pdf.ln(9)

    pdf.set_font("Amiri", "", 10.5)
    for i, r in enumerate(results):
        fill = (245, 246, 250) if i % 2 == 0 else (255, 255, 255)
        pdf.set_fill_color(*fill)
        pdf.set_x(start_x)

        sig_text = "نعم ✓" if r.significant else "لا"
        sig_color = GOOD if r.significant else MUTED
        row_values = [
            (_visual(BAND_LABELS_AR.get(r.band, r.band)), INK),
            (_fmt(r.control_mean), INK),
            (_fmt(r.intention_mean), INK),
            (_fmt(r.delta_pct, 1), (GOOD if r.delta_pct == r.delta_pct and r.delta_pct >= 0 else BAD)),
            (_fmt(r.p_value, 4), INK),
            (_visual(sig_text.replace(" ✓", "")), sig_color),
        ]
        for (text, color), w in zip(reversed(row_values), reversed(col_widths)):
            pdf.set_text_color(*color)
            pdf.cell(w, 9, text, align="C", border=0, fill=True)
        pdf.ln(9)

    pdf.set_draw_color(*LINE)
    pdf.line(start_x, pdf.get_y(), start_x + total_w, pdf.get_y())
    pdf.ln(4)
    pdf.set_font("Amiri", "", 9)
    pdf.set_text_color(*MUTED)
    pdf.ar_paragraph(
        "اختبار Welch's t-test بين عينات فترة النية وفترة التحكم لكل موجة، بمستوى دلالة alpha = 0.05.",
        size=9,
        color=MUTED,
    )

    # ------- الرسم البياني -------
    if chart_image_path and os.path.exists(chart_image_path):
        pdf.section_title("الرسم البياني الزمني للموجات")
        page_w = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.image(chart_image_path, x=pdf.l_margin, w=page_w)
        pdf.ln(3)

    # ------- التفسير التلقائي -------
    pdf.section_title("تفسير تلقائي للنتائج")
    pdf.ar_paragraph(interpretation.get("summary", ""), size=11.5)
    pdf.ln(2)
    for note in interpretation.get("band_notes", []):
        pdf.ar_paragraph("• " + note, size=11)
        pdf.ln(1.5)

    pdf.ln(2)
    pdf.ar_paragraph(interpretation.get("caveat", ""), size=9.5, color=(140, 110, 40))
    pdf.ln(4)

    return bytes(pdf.output())
