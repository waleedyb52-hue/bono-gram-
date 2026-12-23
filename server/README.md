# بنوجرام — الخادم (Python)

خادم بنوجرام: الحسابات، والمحاولة المجانية الشهرية، والاشتراك (100 ريال / 30 يوم عبر ميسّر)، ولوحة المالك، والتعلم الآلي:
قراءة التحميص من صورة الحبات، وقياس الطحنة من صورة البن المطحون على بطاقة القياس، ومستشار الإسبريسو.

## التشغيل محليًا

```bash
pip install -r requirements.txt
python -m bnogram.cli init-db
python -m bnogram.cli make-owner you@example.com      # حساب المالك: بلا حدود، ويفتح لوحة المالك
uvicorn bnogram.api.app:app --reload
```

## الاختبارات

```bash
pip install -r requirements-dev.txt
pytest -q                 # 51 اختبار
ruff check bnogram && bandit -q -r bnogram
```

اختبارات المطابقة (`test_parity_*`) تشغّل نسخة الصفحة من المحرك بـ Node وتقارنها بنسخة بايثون، فتحتاج `node`.
اختبارات الصور تقرأ صور `ph/` الحقيقية من مجلد الصفحة (`../app5/ph`).

## النشر

1. انسخ `.env.example` إلى `.env` واملأه. مع `BN_ENV=prod` يرفض الخادم أن يبدأ بلا مفاتيح ميسّر أو بعنوان غير https.
2. `docker build -t bnogram . && docker run --env-file .env -p 8000:8000 -v /srv/bnogram:/srv/bnogram bnogram`
3. ضع أمامه وسيطًا يقدّم https (Caddy أو nginx)، واضبط `FORWARDED_ALLOW_IPS` على عنوان الوسيط وحده.
4. في لوحة ميسّر: أضف Webhook على `https://<عنوانك>/v1/billing/webhook` لأحداث `payment_paid` بنفس `BN_MOYASAR_WEBHOOK_TOKEN`.
5. لعدد مستخدمين كبير: Postgres بدل SQLite (`BN_DATABASE_URL=postgresql+psycopg://...` و`pip install psycopg[binary]`).

## نقاط الواجهة

| الطريق | العمل |
|---|---|
| `POST /v1/auth/register` · `login` · `logout` · `logout-all` | الحساب والجلسات |
| `GET/PATCH /v1/me` · `POST /v1/me/delete` | البيانات والمطاحن وحذف الحساب كاملًا |
| `GET /v1/grinders` | المطاحن المدعومة |
| `POST /v1/beans` | صورة الحبات ← درجة التحميص ورقم الطحنة لـ V60 |
| `POST /v1/grounds` | صورة المطحون + رقم القرص ← القياس، والرقم التالي، ويتعلّم قرص مطحنتك |
| `POST/GET /v1/shots` | مستشار الإسبريسو: الوقت والوزن ← الرقم التالي |
| `POST /v1/feedback` | تصحيح قراءة التحميص |
| `POST /v1/billing/checkout` · `GET .../{id}` · `POST /v1/billing/webhook` | الدفع |
| `/v1/admin/stats` · `users` · `users/{id}/grant` · `users/{id}/stop` · `audit` | لوحة المالك |

## قواعد الأمان المهمة

- المحاولة المجانية تُحسب في الخادم مرة واحدة في الشهر بتوقيت الرياض، بقيد في قاعدة البيانات، فلا يمكن صرفها مرتين ولو أُرسلت 6 طلبات في نفس اللحظة. الصورة الفاشلة لا تُحسب.
- الاشتراك لا يُفعَّل إلا بعد أن يسأل الخادم ميسّر نفسه: الفاتورة فاتورتنا، ومدفوعة، وبالمبلغ والعملة الصحيحة. تكرار الإشعار لا يضيف شهرًا ثانيًا، والتجديد يبدأ من نهاية الشهر الحالي.
- كلمات المرور بـ Argon2id، وتُقفل المحاولات بعد 10 أخطاء، وتُحدّ محاولات الدخول لكل عنوان. الجلسة تُخزَّن كبصمة لا كرمز.
- الطلب الذي يغيّر شيئًا بالكوكي وحدها يُرفض (حماية CSRF). الصور تُفحص بنوعها الحقيقي ومقاسها قبل فتحها.
- ملف نموذج التحميص أرقام JSON (بلا pickle) ويُتحقق من بصمته عند التشغيل.

## إعادة تدريب نموذج التحميص

```bash
python3 -I scripts/cache_roast.py <roast_levels> data_cache.npz
python3 -I scripts/train_roast.py ...             # قارئ الخصائص اللونية -> models/roast_features.json
python3 -I scripts/cnn_roast.py data_cache.npz models/exp 3
python3 -I scripts/blend_roast.py data_cache.npz models/exp_cnn_out.npz models/exp_cnn.json models/roast_features.json models/roast.json
```

تفاصيل الدقة والاختبارات في `REPORT.md`.
