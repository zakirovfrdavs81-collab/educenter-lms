import logging
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Group, ParentStudent, User

logger = logging.getLogger(__name__)


async def send_telegram_message(chat_id: int, text: str) -> bool:
    if not settings.BOT_TOKEN or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{settings.BOT_TOKEN}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"})
            return resp.status_code == 200
    except Exception as exc:
        logger.warning("Telegram xabar yuborishda xatolik: %s", exc)
        return False


async def notify_student_and_parents(db: AsyncSession, student_id: int, message: str) -> int:
    """Send a Telegram notification to the student and all linked parents who have telegram_id."""
    student = await db.get(User, student_id)
    if not student:
        return 0

    targets: set[int] = set()
    if student.telegram_id:
        targets.add(student.telegram_id)

    links = (await db.execute(select(ParentStudent).where(ParentStudent.student_id == student_id))).scalars().all()
    if links:
        parent_ids = [l.parent_id for l in links]
        parents = (await db.execute(select(User).where(User.id.in_(parent_ids)))).scalars().all()
        for p in parents:
            if p.telegram_id:
                targets.add(p.telegram_id)

    sent = 0
    for chat_id in targets:
        if await send_telegram_message(chat_id, message):
            sent += 1
    return sent


async def notify_attendance(db: AsyncSession, group_id: int, student_id: int, status: str, day_str: str) -> None:
    student = await db.get(User, student_id)
    group = await db.get(Group, group_id)
    if not student or not group:
        return

    status_uz = {
        "present": "✅ Darsga keldi",
        "late": "⏰ Darsga kechikib keldi",
        "absent": "❌ Darsga kelmadi",
    }.get(status, status)

    text = (
        f"📅 <b>Davomat xabarnomasi</b>\n\n"
        f"👤 O'quvchi: <b>{student.full_name}</b>\n"
        f"📚 Guruh: <b>{group.name}</b>\n"
        f"🗓 Sana: <b>{day_str}</b>\n"
        f"📌 Holat: <b>{status_uz}</b>"
    )
    await notify_student_and_parents(db, student_id, text)


async def notify_grade(db: AsyncSession, group_id: int, student_id: int, title: str, score: int, comment: str) -> None:
    student = await db.get(User, student_id)
    group = await db.get(Group, group_id)
    if not student or not group:
        return

    text = (
        f"⭐ <b>Yangi baho qo'yildi!</b>\n\n"
        f"👤 O'quvchi: <b>{student.full_name}</b>\n"
        f"📚 Guruh: <b>{group.name}</b>\n"
        f"📝 Mavzu: <b>{title}</b>\n"
        f"🏆 Ball: <b>{score} / 100</b>"
    )
    if comment:
        text += f"\n💬 Ustoz izohi: <i>{comment}</i>"
    await notify_student_and_parents(db, student_id, text)


async def notify_coins(db: AsyncSession, group_id: int, student_id: int, amount: int, reason: str, total_coins: int) -> None:
    student = await db.get(User, student_id)
    group = await db.get(Group, group_id)
    if not student or not group:
        return

    sign = "+" if amount > 0 else ""
    text = (
        f"🪙 <b>PDP Coin yangilandi!</b>\n\n"
        f"👤 O'quvchi: <b>{student.full_name}</b>\n"
        f"📚 Guruh: <b>{group.name}</b>\n"
        f"✨ Miqdor: <b>{sign}{amount} coin</b>\n"
        f"📝 Sabab: <i>{reason}</i>\n"
        f"💰 Jami balans: <b>{total_coins} 🪙</b>"
    )
    await notify_student_and_parents(db, student_id, text)
