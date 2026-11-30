# 🏫 16-MAKTAB Telegram Bot

Python 3.12 • Aiogram 3 • SQLAlchemy 2 (async) • Alembic • FastAPI • SQLite yoki PostgreSQL • Redis (ixtiyoriy) • Docker • Nginx

## ⚡ Tez ishga tushirish (Docker kerak emas)
1. `.env` da `ADMIN_IDS=` ga o'z Telegram ID ingizni yozing (@userinfobot dan oling).
2. Windows: `run.bat` ni ikki marta bosing (yoki PyCharm terminalida: `pip install -r requirements.txt`, `alembic upgrade head`, `python -m src.main`). Mac/Linux: `./run.sh`.
3. Botga `/start`, admin panel uchun `/admin`.

Ma'lumotlar `school16.db` (SQLite) faylida saqlanadi.

## 🚀 Birinchi sozlash (admin Telegram'ning o'zidan)
`/admin` → quyidagi tartibda:
1. **🏫 Sinflar** va **📘 Fanlar**: nomlarni yuboring (vergul bilan bir nechtasini).
2. **🗓 Dars Jadvali**: sinf → «Butun haftani bir xabarda kiritish».
3. O'quvchilar botga kirib **Profil › Sinfni tanlash** qiladi; o'qituvchilar **O'qituvchi** rolini tanlaydi, siz **👩‍🏫 O'qituvchilarni Tasdiqlash** orqali tasdiqlaysiz.
4. Ota-ona **Profil › Farzandni ulash** orqali farzandning kodini kiritadi (kod o'quvchi Profilida).

## 🛠 Admin istalgan vaqtda Telegramdan boshqaradi
**Menyu orqali** (`/admin`):
- 📢 **Yangiliklar:** yaratish, ✏️ tahrirlash (sarlavha, matn, rasm/video/hujjat), 🗑 o'chirish, 📣 hozir yuborish, ⏰ **belgilangan vaqtga rejalash** (avtomatik yuboriladi), «Rejalashtirilganlar» ro'yxati.
- 📥 **Excel'dan dars jadvali (hamma sinf birdan):** admin `.xlsx` faylni botga yuboradi (istalgan vaqtda) → bot tahlil qilib qaysi sinfga nima joylashini ko'rsatadi → admin tasdiqlaydi → jadval joylashadi va sinflarga xabar boradi. Yo'q sinflar avtomatik yaratiladi. Menyuda: `/admin › Dars Jadvali › Excel'dan yuklash` (u yerda **Shablon** va **Joriy jadval** (Excelga eksport) ham bor).
  Fayl ko'rinishi: har sinf uchun alohida varaq (varaq nomi = sinf, masalan `9-A`), birinchi qatorda kunlar (Dushanba…Shanba, rus/ingliz nomlari ham bo'ladi), pastda darslar. Yoki bitta varaqda: `Sinf | Kun | № | Fan | Vaqt`.
- 🗓 **Dars jadvali:** bitta kunni o'zgartirish • **butun haftani bitta xabarda** kiritish • kunni boshqa kunlarga nusxalash • boshqa sinfdan nusxa olish • ⚠️ **kunlik o'zgarish** (faqat bitta sana uchun, doimiy jadval buzilmaydi). Har o'zgarishda sinfga xabar boradi.

**Tezkor buyruqlar** (menyusiz, bir qatorda; `/help_admin` hammasini ko'rsatadi):
```
/yangilik Sarlavha | Matn                      - hammaga darhol
/yangilik 9-A | Sarlavha | Matn                - faqat 9-A ga
/rejalash 25.12.2026 09:00 | Sarlavha | Matn   - vaqtga rejalash (Toshkent vaqti)
/xabar Matn                                    - oddiy xabar (saqlanmaydi)
/jadval 9-A                                    - haftalik jadvalni ko'rish
/jadval 9-A dush 1. Matematika 08:30; 2. Fizika 09:25   - kunni o'zgartirish
/stat                                          - qisqa statistika
```
Telegram'dagi «/» menyusida bu buyruqlar faqat adminga ko'rinadi.

## ✅ Funksiyalar
**Admin (hammasi Telegramdan):** yangiliklar (matn/rasm/video/hujjat, sinfga yoki hammaga, yuborish, o'chirish) • tadbirlar va yig'ilishlar • dars jadvali • sinflar, fanlar • foydalanuvchilar (qidirish, rol, sinf, tasdiqlash, bloklash) • kutubxona • olimpiadalar (natija, ishtirokchilar, sertifikatlar) • so'rovnomalar (anonim, diagramma, CSV) • murojaatlarga javob • analytics (DAU/WAU/MAU, top sinf/o'qituvchi/o'quvchi) • Excel va PDF eksport • backup • 2FA (`/2fa`) • audit log.
**O'qituvchi:** uy vazifasi • sinfga e'lon • material yuklash • davomat • test yaratish • baholash • o'quvchilar ro'yxati • sinf statistikasi • rag'bat (ball) berish.
**O'quvchi:** jadval • uy vazifalari • yangiliklar (layk, saqlash, ulashish) • tadbirlar • kutubxona (qidiruv) • reyting • olimpiada • baholar • statistika • testlar • so'rovnomalar • bildirishnomalar • murojaat.
**Ota-ona:** farzand davomati, baholari, vazifalari, yutuqlari • yig'ilishlar • o'qituvchi bilan yozishma • bildirishnomalar.
**Hamma:** 🌐 Tarjimon (UZ/EN/RU, avto aniqlash) • 3 tilli interfeys.

## 🪪 Shaxsiy kabinet (o'quvchi va ota-ona)
Menyudagi **🪪 Shaxsiy Kabinet** tugmasi. Birinchi kirishda login va parol yaratiladi, keyin har safar login + parol bilan kiriladi.
- **Ichida:** umumiy ko'rsatkichlar kartasi (o'rtacha baho, davomat %, reyting o'rni, ball, faol vazifalar, sertifikatlar) • 📊 baholar (fan bo'yicha) • ✅ davomat • 📝 uy vazifalari (muddat belgilari) • 🏆 reyting va keyingi nishon • 📜 sertifikatlar.
- **Ota-ona:** o'z login/parolini yaratadi va faqat **ulangan farzandining** kabinetini ko'radi (bir nechta farzand bo'lsa tanlaydi).
- **Xavfsizlik:** parol hash qilib saqlanadi (PBKDF2, har kimga alohida tuz), parol yozilgan xabar chatdan o'chiriladi, 5 marta xato kiritilsa 15 daqiqa qulflanadi, sessiya 2 soat harakatsizlikdan keyin tugaydi, `Chiqish` tugmasi bor. Admin `/admin › Foydalanuvchilar › 🔑 Kabinet parolini tiklash` orqali parolni unutganlarga yordam beradi.

## 📜 Sertifikatlar
- **O'qituvchi/admin:** menyuda **📜 Sertifikat Berish** → sinf → o'quvchi → sarlavha. Bot **PDF sertifikatni o'zi yaratadi** (raqam, sana, kim bergani bilan), o'quvchiga yuboradi, ota-onaga xabar beradi.
- **O'quvchi:** kabinetda barcha sertifikatlarini ko'radi va qayta yuklab oladi; olimpiadaga yuklagan sertifikatlari ham shu yerda; o'zi ham qo'shishi mumkin («tasdiqlanmagan» deb belgilanadi).
- **Tekshirish:** istalgan odam `/tekshir S16-2026-ABC123` yuborib sertifikat haqiqiyligini (egasi, nomi, sanasi, kim bergani) tekshiradi.
- PDF'da kirill harflar va maxsus belgilar to'g'ri chiqishi uchun kompyuterda Arial (Windows) yoki DejaVu shrifti bo'lishi kerak.

## 🌐 Tarjimon
Kalitsiz ishlaydi (Google Translate'ning ommaviy so'rov manzili). Bu rasmiy API emas, shuning uchun Google uni o'zgartirishi yoki cheklashi mumkin. AI kaliti ulangan bo'lsa, tarjimon zaxira sifatida AI dan foydalanadi.

## 🤖 AI modullar (kalit kerak)
AI Assistant, Tutor, Math Solver, Insho, Grammar Checker, Quiz Generator. `.env` ga bitta kalit yozing va botni qayta ishga tushiring:
- `GEMINI_API_KEY` (aistudio.google.com/apikey) yoki `ANTHROPIC_API_KEY` yoki `OPENAI_API_KEY`.
Foydalanuvchi limiti: `AI_DAILY_LIMIT` (kuniga, admin uchun cheksiz). Holatni `/admin › AI Modullar` da ko'rasiz.

## 🔐 Xavfsizlik
- Admin faqat `ADMIN_IDS` orqali; `/2fa` bilan Google Authenticator kodi (har 12 soatda).
- O'qituvchi funksiyalari faqat admin tasdiqlagandan keyin.
- Redis'siz xotirada anti-spam; Redis bor bo'lsa (`REDIS_URL`) u ishlatiladi.
- Tokenni `.env` da saqlang, GitHub'ga yuklamang.

## 🐳 Production (Docker + PostgreSQL + Redis + Nginx)
`docker compose up -d --build` (Docker Compose'da DATABASE_URL va REDIS_URL avtomatik beriladi). Webhook: `.env` da `USE_WEBHOOK=true`, `WEBHOOK_URL`, `WEBHOOK_SECRET`; `nginx/nginx.conf` da domenni almashtiring; `docker compose --profile prod up -d`.

## ⬆️ Yangilashda
Yangi versiyani o'rnatgach: `pip install -r requirements.txt` va `alembic upgrade head` (yangi jadval/ustunlar uchun). Ma'lumotlaringiz saqlanadi.

## 🧪 Testlar
`pip install -r requirements-dev.txt` → `pytest -q`. Test har bir rol uchun asosiy oqimlarni o'tadi va ekrandagi barcha tugmalarni avtomatik bosib chiqadi.

## Bilib qo'ying
- Yangi bo'limlarning matnlari hozircha o'zbek tilida (menyu va asosiy xabarlar 3 tilli).
- Ro'yxatlar qisqa (oxirgi 8-20 ta), sahifalash yo'q.
- Ommaviy yuborish sekin (Telegram limiti sababli ~20 xabar/soniya).
- PDF hisobotda kirill harflar uchun kompyuterda Arial/DejaVu shrifti kerak.
