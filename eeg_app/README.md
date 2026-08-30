# 🧠 محلل موجات الدماغ — Muse 2 · Mind Monitor

تطبيق ويب تفاعلي مبني بـ **Python + Streamlit** لتحليل بيانات EEG المُصدَّرة من تطبيق
**Mind Monitor** (لجهاز Muse 2)، بمقارنة إحصائية بين "فترة تحكم" و"فترة نية"،
مع رسوم بيانية تفاعلية، تفسير تلقائي للنتائج، وتقرير PDF قابل للتنزيل.

---

## 1) مكونات المشروع

```
eeg_app/
├── app.py                 # واجهة Streamlit الرئيسية
├── data_processing.py      # تحميل/تنظيف البيانات + الإحصاء (t-test)
├── charts.py                # بناء الرسوم البيانية Plotly وبطاقات المقاييس
├── interpretation.py       # التفسير التلقائي للنتائج (نص عربي)
├── pdf_report.py            # مولّد تقرير PDF (بخط عربي مُدمج)
├── requirements.txt         # مكتبات Python المطلوبة
├── packages.txt              # حزمة نظام Chromium (اختيارية، لتضمين الرسم في PDF)
├── .streamlit/config.toml    # إعدادات الثيم الافتراضية لـ Streamlit
└── assets/fonts/              # خط Amiri العربي (لِتقرير PDF)
```

---

## 2) التشغيل محلياً على جهازك

**المتطلبات:** Python 3.10 فأعلى.

```bash
# 1. أنشئ بيئة افتراضية (اختياري لكن مفضّل)
python -m venv venv
source venv/bin/activate      # على Windows: venv\Scripts\activate

# 2. ثبّت المكتبات
pip install -r requirements.txt

# 3. شغّل التطبيق
streamlit run app.py
```

سيفتح المتصفح تلقائياً على `http://localhost:8501`.

### تفعيل تضمين الرسم البياني داخل تقرير PDF (اختياري)

توليد صورة الرسم البياني داخل تقرير PDF يعتمد على مكتبة `kaleido`، والتي تحتاج إلى
متصفح Chrome/Chromium مثبّت على جهازك. إن لم يكن لديك متصفح Chrome بالفعل، شغّل
مرة واحدة (يتطلب اتصال إنترنت):

```bash
plotly_get_chrome -y
```

> ⚠️ إن لم يتوفر Chrome/Chromium، سيعمل التطبيق بشكل طبيعي تماماً، وسيُنشئ تقرير PDF
> يحوي كل النتائج والتفسير — فقط بدون صورة الرسم البياني المضمّنة.

---

## 3) النشر على Streamlit Community Cloud (مجاني)

اتبع هذه الخطوات بالتفصيل:

### الخطوة 1 — إنشاء مستودع GitHub

1. أنشئ حساباً على [github.com](https://github.com) إن لم يكن لديك واحد.
2. أنشئ مستودعاً (Repository) جديداً، مثلاً باسم `eeg-mind-monitor-analyzer`.
3. ارفع جميع ملفات هذا المشروع (`app.py`, `data_processing.py`, `charts.py`,
   `interpretation.py`, `pdf_report.py`, `requirements.txt`, `packages.txt`,
   `.streamlit/`, `assets/`) إلى المستودع. يمكنك ذلك عبر واجهة GitHub
   (Add file → Upload files) أو عبر Git من سطر الأوامر:

```bash
git init
git add .
git commit -m "النسخة الأولى من تطبيق تحليل موجات الدماغ"
git branch -M main
git remote add origin https://github.com/USERNAME/eeg-mind-monitor-analyzer.git
git push -u origin main
```

### الخطوة 2 — ربط المستودع بـ Streamlit Cloud

1. اذهب إلى [share.streamlit.io](https://share.streamlit.io) وسجّل الدخول بحساب GitHub.
2. اضغط **"New app"**.
3. اختر المستودع الذي رفعت إليه الملفات، ثم اختر الفرع `main`.
4. في خانة **"Main file path"** اكتب: `app.py`.
5. اضغط **"Deploy"**.

سيقوم Streamlit Cloud تلقائياً بـ:
- قراءة `requirements.txt` وتثبيت مكتبات Python.
- قراءة `packages.txt` وتثبيت حزمة `chromium` على مستوى النظام (تُستخدم من
  طرف `kaleido` لتصدير صورة الرسم البياني داخل تقرير PDF).
- قراءة `.streamlit/config.toml` لتطبيق الثيم الداكن الافتراضي.

بعد دقيقة أو دقيقتين سيصبح تطبيقك متاحاً على رابط عام بصيغة:
`https://USERNAME-eeg-mind-monitor-analyzer.streamlit.app`

### الخطوة 3 — التحديث لاحقاً

أي تعديل تدفعه (`git push`) إلى فرع `main` على GitHub سيُعاد نشره تلقائياً على
نفس الرابط خلال ثوانٍ.

### مشاكل شائعة عند النشر

| المشكلة | الحل |
|---|---|
| خطأ عند تثبيت `kaleido` | تأكد أن `kaleido>=1.0.0` مكتوبة في `requirements.txt` |
| لا تظهر صورة الرسم داخل PDF | تأكد من وجود ملف `packages.txt` يحوي `chromium` في جذر المستودع، ثم أعد النشر (Reboot app) |
| الخط العربي لا يظهر بشكل صحيح في PDF | تأكد أن مجلد `assets/fonts/` (يحوي `Amiri-Regular.ttf` و `Amiri-Bold.ttf`) مرفوع ضمن المستودع فعلياً |
| التطبيق بطيء عند رفع ملفات كبيرة | ملفات Mind Monitor الطويلة (جلسات تزيد عن 30 دقيقة) قد تحتوي عشرات آلاف الصفوف؛ هذا طبيعي وسيستغرق التحليل بضع ثوانٍ إضافية فقط |

---

## 4) بدائل نشر أخرى (اختصاراً)

- **Hugging Face Spaces:** أنشئ Space جديد بنوع "Streamlit"، وارفع نفس الملفات.
- **خادمك الخاص / VPS:** ثبّت المتطلبات ثم شغّل:
  `streamlit run app.py --server.port 80 --server.address 0.0.0.0`
  (يفضَّل خلف Nginx/HTTPS في بيئة إنتاج فعلية).
- **Docker:** يمكن تغليف نفس الملفات بصورة Docker تعتمد على `python:3.11-slim`
  مع تثبيت `requirements.txt` و`packages.txt` عبر `apt-get`.

---

## 5) ملاحظات منهجية مهمة

- **مقياس جودة الاتصال (HSI):** حسب مقياس Muse — القيمة `1` تعني اتصالاً ممتازاً،
  `2` متوسطاً، و`4` ضعيفاً/غير متصل. التطبيق يستبعد أي قراءة تكون فيها جودة أي
  قطب أسوأ من العتبة المختارة.
- **إزالة التداخل العضلي:** يعتمد التطبيق على أحداث الرمش (`blink`) وشد الفك
  (`jaw_clench`) المسجّلة في عمود `Elements` من Mind Monitor، ويستبعد قراءات EEG
  الواقعة ضمن نافذة زمنية قريبة (قابلة للتعديل) من هذه الأحداث.
- **الاختبار الإحصائي:** يُستخدم اختبار **Welch's t-test** (لا يفترض تساوي
  التباين بين المجموعتين) للمقارنة بين متوسط كل موجة في فترة التحكم مقابل فترة
  النية.
- **التفسير التلقائي:** نصوص تعليمية استكشافية مبنية على الأدبيات العامة لأبحاث
  التأمل والنية، وهي **ليست تشخيصاً طبياً أو نفسياً**. يُنصح دائماً بقراءة
  النتائج كاتجاهات عامة عبر عدة جلسات لا كحكم نهائي من جلسة واحدة.
