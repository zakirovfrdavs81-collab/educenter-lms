import asyncio
import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    MenuButtonWebApp,
    Message,
    ReplyKeyboardMarkup,
    WebAppInfo,
)
from sqlalchemy import func, select

from app.config import settings
from app.database import AsyncSessionLocal, init_db
from app.main import build_student_report
from app.models import Attendance, Course, Enrollment, Grade, Group, ParentStudent, Payment, User
from app.seed import seed_demo_data

router = Router()

DEMO_PHONES = {
    "manager": "+998900000000",
    "admin": "+998901111111",
    "teacher": "+998902222222",
    "student": "+998903333333",
    "parent": "+998904444444",
}

ROLE_TITLES = {
    "manager": "👑 Menejer",
    "admin": "🛡️ Admin",
    "teacher": "👨‍🏫 O'qituvchi",
    "student": "🎓 O'quvchi",
    "parent": "👨‍👩‍👦 Ota-ona",
}


def webapp_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📱 O'quv Markazi Web App'ni ochish",
                    web_app=WebAppInfo(url=settings.WEBAPP_URL),
                )
            ],
            [
                InlineKeyboardButton(
                    text="🤖 PDP Junior Telegram botini ochish",
                    url="https://t.me/pdpjunioruz_bot",
                )
            ],
        ]
    )


def role_menu_keyboard(role: str | None) -> ReplyKeyboardMarkup:
    webapp_btn = KeyboardButton(text="📱 Web App", web_app=WebAppInfo(url=settings.WEBAPP_URL))
    if role in ("manager", "admin"):
        rows = [
            [KeyboardButton(text="📊 Statistika"), KeyboardButton(text="💳 Qarzdorlar")],
            [KeyboardButton(text="📚 Kurslarimiz"), webapp_btn],
        ]
    elif role == "teacher":
        rows = [
            [KeyboardButton(text="👥 Guruhlarim"), KeyboardButton(text="📈 Ish faoliyatim")],
            [KeyboardButton(text="📚 Kurslarimiz")],
            [webapp_btn],
        ]
    elif role == "student":
        rows = [
            [KeyboardButton(text="🎓 Natijalarim"), KeyboardButton(text="📅 Dars jadvalim")],
            [KeyboardButton(text="💳 To'lovlarim"), KeyboardButton(text="🪙 Coin balansim")],
            [webapp_btn],
        ]
    elif role == "parent":
        rows = [
            [KeyboardButton(text="👨‍👩‍👦 Farzandim natijalari"), KeyboardButton(text="💳 To'lovlar holati")],
            [KeyboardButton(text="📚 Kurslarimiz"), webapp_btn],
        ]
    else:
        rows = [
            [KeyboardButton(text="📞 Telefon raqamni yuborish", request_contact=True)],
            [KeyboardButton(text="📚 Kurslarimiz")],
        ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)


def normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits.startswith("998") and len(digits) == 9:
        digits = "998" + digits
    return "+" + digits


async def get_linked_user(telegram_id: int) -> User | None:
    async with AsyncSessionLocal() as db:
        return (await db.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()


@router.message(CommandStart())
async def cmd_start(message: Message):
    user = await get_linked_user(message.from_user.id)
    if user:
        await message.answer(
            f"Assalomu alaykum, <b>{user.full_name}</b>!\n"
            f"Sizning rolingiz: <b>{ROLE_TITLES.get(user.role, user.role)}</b>\n\n"
            f"Pastdagi menyudan foydalaning yoki Web App'ni oching.\n"
            f"<i>Taqdimotda boshqa rolga o'tish uchun: /demo</i>",
            parse_mode="HTML",
            reply_markup=role_menu_keyboard(user.role),
        )
    else:
        await message.answer(
            "🎓 <b>PDP Junior</b> botiga xush kelibsiz!\n\n"
            "Hisobingizni ulash uchun pastdagi <b>📞 Telefon raqamni yuborish</b> tugmasini bosing.\n"
            "<i>Yoki test qilish uchun /demo buyrug'ini bosing.</i>",
            parse_mode="HTML",
            reply_markup=role_menu_keyboard(None),
        )


@router.message(Command("demo"))
async def cmd_demo(message: Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="👑 Menejer", callback_data="demo:manager"),
                InlineKeyboardButton(text="🛡️ Admin", callback_data="demo:admin"),
            ],
            [
                InlineKeyboardButton(text="👨‍🏫 O'qituvchi", callback_data="demo:teacher"),
                InlineKeyboardButton(text="🎓 O'quvchi", callback_data="demo:student"),
            ],
            [InlineKeyboardButton(text="👨‍👩‍👦 Ota-ona", callback_data="demo:parent")],
        ]
    )
    await message.answer(
        "🧪 <b>Demo rejim</b> — sinab ko'rmoqchi bo'lgan rolingizni tanlang:",
        parse_mode="HTML",
        reply_markup=kb,
    )


@router.callback_query(F.data.startswith("demo:"))
async def handle_demo_switch(callback: CallbackQuery):
    role = callback.data.split(":", 1)[1]
    phone = DEMO_PHONES.get(role)
    if not phone:
        await callback.answer("Noto'g'ri rol", show_alert=True)
        return

    async with AsyncSessionLocal() as db:
        prev_users = (await db.execute(select(User).where(User.telegram_id == callback.from_user.id))).scalars().all()
        for pu in prev_users:
            pu.telegram_id = None

        target = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
        if not target:
            await callback.answer("Demo foydalanuvchi topilmadi", show_alert=True)
            return

        target.telegram_id = callback.from_user.id
        await db.commit()

    await callback.answer(f"{ROLE_TITLES.get(role, role)} roliga o'tildi!")
    await callback.message.answer(
        f"✅ Siz endi <b>{target.full_name}</b> ({ROLE_TITLES.get(role, role)}) sifatida ulandingiz!\n"
        f"Pastdagi menyu yangilandi.",
        parse_mode="HTML",
        reply_markup=role_menu_keyboard(role),
    )


@router.message(F.contact)
async def handle_contact(message: Message):
    phone = normalize_phone(message.contact.phone_number)
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
        if not user:
            await message.answer(
                f"Kechirasiz, <code>{phone}</code> raqami tizimda topilmadi.\n"
                "Adminga murojaat qiling yoki /demo orqali test qilib ko'ring.",
                parse_mode="HTML",
                reply_markup=role_menu_keyboard(None),
            )
            return

        prev_users = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalars().all()
        for pu in prev_users:
            pu.telegram_id = None

        user.telegram_id = message.from_user.id
        await db.commit()
        role = user.role
        full_name = user.full_name

    await message.answer(
        f"✅ Hisobingiz bog'landi: <b>{full_name}</b> ({ROLE_TITLES.get(role, role)})!",
        parse_mode="HTML",
        reply_markup=role_menu_keyboard(role),
    )


@router.message(F.text == "📚 Kurslarimiz")
async def show_courses(message: Message):
    async with AsyncSessionLocal() as db:
        courses = (await db.execute(select(Course).order_by(Course.id))).scalars().all()
    if not courses:
        await message.answer("Hozircha kurslar yo'q.")
        return

    lines = ["📚 <b>O'quv markazimiz kurslari:</b>\n"]
    for c in courses:
        lines.append(
            f"• <b>{c.title}</b>\n"
            f"  💰 {c.monthly_price:,} so'm/oy • ⏳ {c.duration_months} oy\n"
            f"  <i>{c.description}</i>"
        )
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=webapp_inline_keyboard())


@router.message(F.text == "📊 Statistika")
async def show_admin_stats(message: Message):
    user = await get_linked_user(message.from_user.id)
    if not user or user.role not in ("manager", "admin"):
        await message.answer("Bu bo'lim faqat Menejer va Admin uchun.")
        return

    async with AsyncSessionLocal() as db:
        students = await db.scalar(select(func.count(User.id)).where(User.role == "student")) or 0
        teachers = await db.scalar(select(func.count(User.id)).where(User.role == "teacher")) or 0
        parents = await db.scalar(select(func.count(User.id)).where(User.role == "parent")) or 0
        groups = await db.scalar(select(func.count(Group.id))) or 0
        paid = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "paid")) or 0
        pending = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status != "paid")) or 0

    await message.answer(
        f"📊 <b>O'quv markazi statistikasi</b>\n\n"
        f"🎓 O'quvchilar: <b>{students}</b> ta\n"
        f"👨‍🏫 O'qituvchilar: <b>{teachers}</b> ta\n"
        f"👨‍👩‍👦 Ota-onalar: <b>{parents}</b> ta\n"
        f"👥 Guruhlar: <b>{groups}</b> ta\n\n"
        f"💵 Tushum: <b>{paid:,} so'm</b>\n"
        f"⏳ Kutilmoqda: <b>{pending:,} so'm</b>",
        parse_mode="HTML",
        reply_markup=webapp_inline_keyboard(),
    )


@router.message(F.text == "💳 Qarzdorlar")
async def show_debtors(message: Message):
    user = await get_linked_user(message.from_user.id)
    if not user or user.role not in ("manager", "admin"):
        await message.answer("Bu bo'lim faqat Menejer va Admin uchun.")
        return

    async with AsyncSessionLocal() as db:
        rows = (await db.execute(select(Payment).where(Payment.status != "paid").order_by(Payment.id.desc()))).scalars().all()
        if not rows:
            await message.answer("✅ Hozircha qarzdor o'quvchilar yo'q!")
            return
        users_map = {u.id: u.full_name for u in (await db.execute(select(User))).scalars().all()}
        groups_map = {g.id: g.name for g in (await db.execute(select(Group))).scalars().all()}

    lines = ["💳 <b>To'lanmagan to'lovlar (Qarzdorlik):</b>\n"]
    for p in rows[:15]:
        lines.append(f"• <b>{users_map.get(p.student_id, '')}</b> ({groups_map.get(p.group_id, '')}, {p.month_label}) — <b>{p.amount:,} so'm</b>")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "👥 Guruhlarim")
async def show_teacher_groups(message: Message):
    user = await get_linked_user(message.from_user.id)
    if not user or user.role != "teacher":
        await message.answer("Bu bo'lim faqat O'qituvchilar uchun.")
        return

    async with AsyncSessionLocal() as db:
        groups = (await db.execute(select(Group).where(Group.teacher_id == user.id))).scalars().all()
        if not groups:
            await message.answer("Sizga hali guruh biriktirilmagan.")
            return
        lines = ["👥 <b>Sizning guruhlaringiz:</b>\n"]
        for g in groups:
            cnt = await db.scalar(select(func.count(Enrollment.id)).where(Enrollment.group_id == g.id)) or 0
            lines.append(f"• <b>{g.name}</b> ({cnt} o'quvchi)\n  🕒 {g.schedule_text} | {g.room}")
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=webapp_inline_keyboard())


@router.message(F.text == "📈 Ish faoliyatim")
async def show_teacher_activity(message: Message):
    user = await get_linked_user(message.from_user.id)
    if not user or user.role != "teacher":
        await message.answer("Bu bo'lim faqat O'qituvchilar uchun.")
        return

    async with AsyncSessionLocal() as db:
        groups = (await db.execute(select(Group).where(Group.teacher_id == user.id))).scalars().all()
        group_ids = [g.id for g in groups]
        attendance_count = 0
        grade_count = 0
        student_count = 0
        if group_ids:
            attendance_count = await db.scalar(
                select(func.count(Attendance.id)).where(Attendance.group_id.in_(group_ids))
            ) or 0
            grade_count = await db.scalar(
                select(func.count(Grade.id)).where(Grade.group_id.in_(group_ids))
            ) or 0
            student_ids = (
                await db.execute(select(Enrollment.student_id).where(Enrollment.group_id.in_(group_ids)).distinct())
            ).scalars().all()
            student_count = len(set(student_ids))

    lines = [
        "📈 <b>O'qituvchi ish faoliyati</b>\n",
        f"👤 <b>{user.full_name}</b>",
        f"📚 Guruhlar: <b>{len(groups)} ta</b>",
        f"🎓 O'quvchilar: <b>{student_count} ta</b>",
        f"📅 Davomat yozuvlari: <b>{attendance_count} ta</b>",
        f"⭐ Qo'yilgan baholar: <b>{grade_count} ta</b>\n",
        "<b>Dars jadvali:</b>",
    ]
    if groups:
        for g in groups:
            lines.append(f"• {g.name}: {g.schedule_text} | {g.room}")
    else:
        lines.append("Hozircha guruh biriktirilmagan")

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=webapp_inline_keyboard())


@router.message(F.text.in_({"/natija", "🎓 Natijalarim", "👨‍👩‍👦 Farzandim natijalari"}))
async def cmd_result(message: Message):
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if not user:
            await message.answer("Avval /start bosib telefon raqamingizni bog'lang yoki /demo bosing.")
            return

        if user.role == "student":
            rep = await build_student_report(user, db)
            grades_txt = "\n".join(
                f"  • {g['title']}: <b>{g['score']}</b> ball" for g in rep["grades"][:3]
            ) or "  Hali baho yo'q"
            await message.answer(
                f"🎓 <b>{user.full_name}</b>\n"
                f"📅 Davomat: <b>{rep['attendance_rate']}%</b>\n"
                f"⭐ O'rtacha ball: <b>{rep['average_grade'] or '—'}</b>\n\n"
                f"🪙 PDP Coin: <b>{rep['coins']} coin</b>\n\n"
                f"<b>So'nggi baholar:</b>\n{grades_txt}",
                parse_mode="HTML",
                reply_markup=webapp_inline_keyboard(),
            )
        elif user.role == "parent":
            links = (await db.execute(select(ParentStudent).where(ParentStudent.parent_id == user.id))).scalars().all()
            if not links:
                await message.answer("Sizga hali farzand biriktirilmagan.")
                return
            for link in links:
                child = await db.get(User, link.student_id)
                if child:
                    rep = await build_student_report(child, db)
                    grades_txt = "\n".join(
                        f"  • {g['title']}: <b>{g['score']}</b> ball" for g in rep["grades"][:3]
                    ) or "  Hali baho yo'q"
                    await message.answer(
                        f"👨‍🎓 Farzandingiz: <b>{child.full_name}</b>\n"
                        f"📅 Davomat: <b>{rep['attendance_rate']}%</b>\n"
                        f"⭐ O'rtacha ball: <b>{rep['average_grade'] or '—'}</b>\n\n"
                        f"🪙 PDP Coin: <b>{rep['coins']} coin</b>\n\n"
                        f"<b>So'nggi baholar:</b>\n{grades_txt}",
                        parse_mode="HTML",
                        reply_markup=webapp_inline_keyboard(),
                    )
        else:
            await message.answer("Boshqaruv paneli uchun Web App'ni oching:", reply_markup=webapp_inline_keyboard())


@router.message(F.text == "📅 Dars jadvalim")
async def show_student_schedule(message: Message):
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if not user or user.role != "student":
            await message.answer("Bu bo'lim faqat O'quvchilar uchun.")
            return
        rep = await build_student_report(user, db)
    if not rep["groups"]:
        await message.answer("Siz hali guruhga qo'shilmagansiz.")
        return
    lines = ["📅 <b>Dars jadvalingiz:</b>\n"]
    for g in rep["groups"]:
        lines.append(f"• <b>{g['name']}</b> ({g['course_title']})\n  👨‍🏫 {g['teacher_name']}\n  🕒 {g['schedule_text']} | {g['room']}")
    await message.answer("\n".join(lines), parse_mode="HTML")


@router.message(F.text == "🪙 Coin balansim")
async def show_coin_balance(message: Message):
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if not user or user.role != "student":
            await message.answer("Coin balansini faqat O'quvchi ko'ra oladi.")
            return
        rep = await build_student_report(user, db)

    lines = [f"🪙 <b>PDP Coin balansi:</b> <b>{rep['coins']} coin</b>\n"]
    txs = rep["coin_transactions"]
    if not txs:
        lines.append("Hozircha coin harakati yo'q.")
    else:
        lines.append("<b>Oxirgi harakatlar:</b>")
        for tx in txs[:8]:
            sign = "+" if tx["amount"] > 0 else ""
            lines.append(
                f"• {sign}{tx['amount']} 🪙 — {tx['reason']} "
                f"({tx['created_at']})"
            )
    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=webapp_inline_keyboard())


@router.message(F.text.in_({"💳 To'lovlarim", "💳 To'lovlar holati"}))
async def show_payments_status(message: Message):
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.telegram_id == message.from_user.id))).scalar_one_or_none()
        if not user:
            await message.answer("Avval /start bosing.")
            return

        reports = []
        if user.role == "student":
            reports.append(await build_student_report(user, db))
        elif user.role == "parent":
            links = (await db.execute(select(ParentStudent).where(ParentStudent.parent_id == user.id))).scalars().all()
            for l in links:
                child = await db.get(User, l.student_id)
                if child:
                    reports.append(await build_student_report(child, db))

    if not reports:
        await message.answer("Ma'lumot topilmadi.")
        return

    lines = ["💳 <b>To'lovlar holati:</b>\n"]
    for rep in reports:
        lines.append(f"👤 <b>{rep['student']['full_name']}</b>:")
        if not rep["payments"]:
            lines.append("  To'lovlar yo'q")
        for p in rep["payments"]:
            st = "✅ To'langan" if p["status"] == "paid" else "⏳ Kutilmoqda"
            lines.append(f"  • {p['month_label']} ({p['group_name']}): <b>{p['amount']:,} so'm</b> — {st}")
    await message.answer("\n".join(lines), parse_mode="HTML")


def faq_intent(text: str) -> str | None:
    text = text.casefold().replace("’", "'").replace("ʻ", "'").replace("`", "'")
    intents = (
        ("courses", ("kurs", "narx", "narxi", "qancha turadi", "oyiga qancha")),
        ("registration", ("yozil", "ro'yxat", "qabul", "akkaunt", "hisobim")),
        ("schedule", ("jadval", "dars qachon", "dars vaqti", "dars soat")),
        ("payments", ("to'lov", "tolov", "qarz", "qarzdor")),
        ("results", ("natija", "baho", "davomat", "coin balans")),
        ("location", ("manzil", "filial", "qayerda", "telefon raqam")),
        ("greeting", ("salom", "assalomu alaykum")),
        ("help", ("yordam", "nima qila ol", "qanday ishl", "qanday foydalan")),
    )
    for intent, keywords in intents:
        if any(keyword in text for keyword in keywords):
            return intent
    return None


@router.message()
async def fallback_message(message: Message):
    intent = faq_intent(message.text or "")
    if intent == "courses":
        await show_courses(message)
        return
    if intent == "schedule":
        await show_student_schedule(message)
        return
    if intent == "payments":
        await show_payments_status(message)
        return
    if intent == "results":
        await cmd_result(message)
        return
    if intent == "registration":
        await message.answer(
            "Hisobingizni ulash uchun /start bosing va ro'yxatdan o'tgan telefon raqamingizni yuboring. "
            "Sinab ko'rish uchun /demo buyrug'idan foydalaning."
        )
        return
    if intent == "location":
        await message.answer("Filial manzili va aloqa raqami bot ma'lumotlariga kiritilmagan.")
        return
    if intent in ("greeting", "help"):
        await message.answer(
            "Assalomu alaykum! Kurslar va narxlar, ro'yxatdan o'tish, dars jadvali, "
            "to'lovlar yoki o'quvchi natijalari haqida so'rashingiz mumkin."
        )
        return

    user = await get_linked_user(message.from_user.id)
    if not user:
        await message.answer(
            "Bu savol bo'yicha tayyor javob topilmadi. Kurslar va narxlar haqida so'rang. "
            "Hisobni ulash uchun /start bosing yoki test uchun /demo buyrug'idan foydalaning.",
            parse_mode="HTML",
            reply_markup=role_menu_keyboard(None),
        )
        return
    await message.answer(
        "Bu savol bo'yicha tayyor javob topilmadi. Kurslar, jadval, to'lovlar yoki natijalar haqida so'rang "
        "yoki quyidagi menyudan foydalaning:",
        parse_mode="HTML",
        reply_markup=role_menu_keyboard(user.role),
    )


async def main():
    logging.basicConfig(level=logging.INFO)
    if not settings.BOT_TOKEN:
        print("DIQQAT: .env faylida BOT_TOKEN kiritilmagan! BotFather'dan token olib .env ga yozing.")
        return

    await init_db()
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session)

    bot = Bot(token=settings.BOT_TOKEN)
    await bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="PDP Junior",
            web_app=WebAppInfo(url=settings.WEBAPP_URL),
        )
    )
    dp = Dispatcher()
    dp.include_router(router)
    print("Aiogram Telegram bot ishga tushdi...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
