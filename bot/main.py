import asyncio
import logging
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from sqlalchemy import select

from app.config import settings
from app.database import AsyncSessionLocal, init_db
from app.main import build_student_report
from app.models import ParentStudent, User
from app.seed import seed_demo_data

router = Router()


def webapp_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="📱 O'quv Markazi Web App'ni ochish",
                    web_app=WebAppInfo(url=settings.WEBAPP_URL),
                )
            ]
        ]
    )


def phone_request_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📞 Telefon raqamni yuborish", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def normalize_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if not digits.startswith("998") and len(digits) == 9:
        digits = "998" + digits
    return "+" + digits


@router.message(CommandStart())
async def cmd_start(message: Message):
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.telegram_id == message.from_user.id))
        ).scalar_one_or_none()

        if user:
            await message.answer(
                f"Assalomu alaykum, <b>{user.full_name}</b>!\n"
                f"Sizning rolingiz: <b>{user.role.upper()}</b>\n\n"
                f"Tizimdan to'liq foydalanish uchun quyidagi tugma orqali Web App'ni oching "
                f"yoki /natija buyrug'ini bering.",
                parse_mode="HTML",
                reply_markup=webapp_keyboard(),
            )
        else:
            await message.answer(
                "🎓 <b>EduCenter LMS</b> botiga xush kelibsiz!\n\n"
                "Hisobingizni ulash uchun telefon raqamingizni yuboring (pastdagi tugmani bosing):",
                parse_mode="HTML",
                reply_markup=phone_request_keyboard(),
            )


@router.message(F.contact)
async def handle_contact(message: Message):
    phone = normalize_phone(message.contact.phone_number)
    async with AsyncSessionLocal() as db:
        user = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
        if not user:
            await message.answer(
                f"Kechirasiz, <code>{phone}</code> raqami tizimda topilmadi.\n"
                "Iltimos, o'quv markazi adminiga murojaat qiling.",
                parse_mode="HTML",
                reply_markup=ReplyKeyboardRemove(),
            )
            return

        user.telegram_id = message.from_user.id
        await db.commit()

        await message.answer(
            f"✅ Hisobingiz muvaffaqiyatli bog'landi: <b>{user.full_name}</b> ({user.role})!",
            parse_mode="HTML",
            reply_markup=ReplyKeyboardRemove(),
        )
        await message.answer("Endi Web App'ni ochishingiz mumkin:", reply_markup=webapp_keyboard())


@router.message(F.text == "/natija")
async def cmd_result(message: Message):
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.telegram_id == message.from_user.id))
        ).scalar_one_or_none()

        if not user:
            await message.answer("Avval /start bosib telefon raqamingizni bog'lang.")
            return

        if user.role == "student":
            rep = await build_student_report(user, db)
            await message.answer(
                f"🎓 <b>{user.full_name}</b>\n"
                f"📅 Davomat: <b>{rep['attendance_rate']}%</b>\n"
                f"⭐ O'rtacha ball: <b>{rep['average_grade'] or '—'}</b>",
                parse_mode="HTML",
                reply_markup=webapp_keyboard(),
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
                    await message.answer(
                        f"👨‍🎓 Farzandingiz: <b>{child.full_name}</b>\n"
                        f"📅 Davomat: <b>{rep['attendance_rate']}%</b>\n"
                        f"⭐ O'rtacha ball: <b>{rep['average_grade'] or '—'}</b>",
                        parse_mode="HTML",
                    )
        else:
            await message.answer("Boshqaruv paneli uchun Web App'ni oching:", reply_markup=webapp_keyboard())


async def main():
    logging.basicConfig(level=logging.INFO)
    if not settings.BOT_TOKEN:
        print("DIQQAT: .env faylida BOT_TOKEN kiritilmagan! BotFather'dan token olib .env ga yozing.")
        return

    await init_db()
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session)

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    print("Aiogram Telegram bot ishga tushdi...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
