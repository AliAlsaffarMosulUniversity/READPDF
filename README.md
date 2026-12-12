# READPDF — قارئ الكتب الرسمية إلى Excel

أداة ويب تقرأ الكتب الرسمية بصيغة PDF وتستخرج منها:

- عنوان الكتاب (الموضوع / م)
- رقم الكتاب (العدد / الرقم)
- تاريخ الكتاب
- اسم الموقّع

تُسجَّل في جدول قابل للتصحيح، ثم تُنزَّل كملف Excel، مع إمكانية الإلحاق بسجل Excel سابق.
تدعم الكتب الممسوحة ضوئياً بالقراءة الضوئية (OCR) للعربية والإنجليزية.

تتم القراءة داخل المتصفح. عند تفعيل Unlimited-OCR تُرسَل صور الصفحات إلى خادمك أنت فقط.

## القراءة بأداة Unlimited-OCR (بايدو)

خيار إضافي لقراءة الكتب الممسوحة ضوئياً والصور بنموذج
[baidu/Unlimited-OCR](https://github.com/baidu/Unlimited-OCR) (رخصة MIT).
النموذج يحتاج كرت شاشة NVIDIA، لذلك يعمل في خادم منفصل، والتطبيق يرسل إليه صور الصفحات.
إذا تعذّر الاتصال بالخادم يرجع التطبيق تلقائياً إلى القراءة الضوئية العادية (Tesseract).

### التشغيل المجاني على Google Colab

1. افتح الدفتر [server/Unlimited_OCR_Colab.ipynb](https://colab.research.google.com/github/AliAlsaffarMosulUniversity/readpdf/blob/main/server/Unlimited_OCR_Colab.ipynb).
2. اختر `Runtime` ← `Change runtime type` ← `T4 GPU`.
3. اختر `Runtime` ← `Run all` وانتظر الرسالة الخضراء.
4. انسخ **الرابط** و**المفتاح** إلى خيار «القراءة بأداة Unlimited-OCR» في التطبيق، ثم اضغط «اختبار الاتصال».

### التشغيل على حاسبة فيها كرت NVIDIA

```bash
cd server
pip install -r requirements.txt
python app.py --port 8000 --key كلمة_سرية
```

ثم ضع في التطبيق الرابط `http://localhost:8000` والمفتاح.

للتجربة بدون نموذج: `UOCR_MOCK=1 python app.py`

تصميم: علي الصفار — alsfarly2@gmail.com
