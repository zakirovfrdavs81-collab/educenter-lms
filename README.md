# PDP Junior — O'quv Markazi Backend + Telegram Web App

3 oylik backend taqdimoti uchun tayyorlangan to'liq loyiha:
- **Backend API:** Python + FastAPI + SQLAlchemy (Async)
- **Telegram Bot:** Python + aiogram 3.x + Telegram Mini App (Web App)
- **Ma'lumotlar bazasi:** PostgreSQL / MySQL / SQLite (`.env` orqali osongina almashadi)
- **5 ta rol:** Menejer (eng katta panel), Admin, O'qituvchi, O'quvchi, Ota-ona

## Ishga tushirish

1. Kutubxonalarni o'rnatish:
```bash
pip install -r requirements.txt
```

2. Web server va Telegram Web App'ni ishga tushirish:
```bash
uvicorn app.main:app --reload --port 8000
```
Brauzerda oching: `http://127.0.0.1:8000`
Swagger API hujjatlari: `http://127.0.0.1:8000/docs`

3. Telegram botni ishga tushirish (ixtiyoriy, `.env` ga `BOT_TOKEN` va HTTPS `WEBAPP_URL` yozgandan keyin):
```bash
python -m bot.main
```
Botda kurslar/narxlar, ro'yxatdan o'tish, jadval, to'lov va natijalar haqida oldindan belgilangan FAQ javoblari mavjud.

## PostgreSQL ulash
`.env` faylida `DATABASE_URL` ni o'zgartiring:
```env
DATABASE_URL=postgresql+asyncpg://postgres:parol@localhost:5432/educenter
```

## Demo hisoblar (parol hammasi uchun: `123456`)
- **Menejer:** `+998900000000`
- **Admin:** `+998901111111`
- **O'qituvchi:** `+998902222222`
- **O'quvchi:** `+998903333333`
- **Ota-ona:** `+998904444444`
