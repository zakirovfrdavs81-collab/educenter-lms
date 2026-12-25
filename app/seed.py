from datetime import date, datetime, timedelta
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_password
from app.models import Attendance, CoinTransaction, Course, Enrollment, Grade, Group, ParentStudent, Payment, User


async def seed_demo_data(db: AsyncSession):
    existing = await db.execute(select(User).limit(1))
    if existing.scalar_one_or_none():
        return

    # Demo users for all 5 roles
    manager = User(
        full_name="Firdavs Zakirov (Menejer)",
        phone="+998900000000",
        password_hash=hash_password("123456"),
        role="manager",
    )
    admin = User(
        full_name="Azizbek Rahimov (Admin)",
        phone="+998901111111",
        password_hash=hash_password("123456"),
        role="admin",
    )
    teacher1 = User(
        full_name="Sardorbek Alimov (Backend Ustoz)",
        phone="+998902222222",
        password_hash=hash_password("123456"),
        role="teacher",
    )
    teacher2 = User(
        full_name="Madina Karimova (IELTS Ustoz)",
        phone="+998902223333",
        password_hash=hash_password("123456"),
        role="teacher",
    )
    student1 = User(
        full_name="Javohir Tursunov",
        phone="+998903333333",
        password_hash=hash_password("123456"),
        role="student",
        coins=120,
    )
    student2 = User(
        full_name="Dilnoza Rustamova",
        phone="+998903334444",
        password_hash=hash_password("123456"),
        role="student",
        coins=145,
    )
    parent1 = User(
        full_name="Olimjon Tursunov (Ota-ona)",
        phone="+998904444444",
        password_hash=hash_password("123456"),
        role="parent",
    )

    db.add_all([manager, admin, teacher1, teacher2, student1, student2, parent1])
    await db.flush()

    # Link parent to student1
    db.add(ParentStudent(parent_id=parent1.id, student_id=student1.id))

    # Courses
    c_backend = Course(
        title="Python Backend (aiogram + FastAPI)",
        description="Telegram botlar, REST API, PostgreSQL va Docker asoslari",
        monthly_price=850000,
        duration_months=6,
    )
    c_ielts = Course(
        title="Ingliz tili (IELTS Pro)",
        description="Academic Reading, Writing, Listening va Speaking tayyorlov",
        monthly_price=650000,
        duration_months=5,
    )
    db.add_all([c_backend, c_ielts])
    await db.flush()

    # Groups
    g_backend = Group(
        name="Backend-12",
        course_id=c_backend.id,
        teacher_id=teacher1.id,
        schedule_text="Du-Chor-Ju | 14:00 - 16:00",
        room="204-xona",
    )
    g_ielts = Group(
        name="IELTS-Morning",
        course_id=c_ielts.id,
        teacher_id=teacher2.id,
        schedule_text="Se-Pay-Sha | 09:00 - 11:00",
        room="105-xona",
    )
    db.add_all([g_backend, g_ielts])
    await db.flush()

    # Enrollments
    db.add_all([
        Enrollment(student_id=student1.id, group_id=g_backend.id),
        Enrollment(student_id=student1.id, group_id=g_ielts.id),
        Enrollment(student_id=student2.id, group_id=g_backend.id),
    ])

    # Attendance for last 3 days
    today = date.today()
    for offset, st1, st2 in [(4, "present", "present"), (2, "late", "present"), (0, "present", "absent")]:
        d = today - timedelta(days=offset)
        db.add(Attendance(group_id=g_backend.id, student_id=student1.id, date=d, status=st1, note=""))
        db.add(Attendance(group_id=g_backend.id, student_id=student2.id, date=d, status=st2, note=""))

    # Grades
    db.add_all([
        Grade(group_id=g_backend.id, student_id=student1.id, title="1-oy Python nazorat", score=92, comment="A'lo natija!"),
        Grade(group_id=g_backend.id, student_id=student1.id, title="Aiogram bot amaliyot", score=88, comment="Inline tugmalar zo'r chiqdi"),
        Grade(group_id=g_ielts.id, student_id=student1.id, title="Mock Speaking", score=75, comment="Fluency ustida ishlash kerak"),
        Grade(group_id=g_backend.id, student_id=student2.id, title="1-oy Python nazorat", score=95, comment="Juda yaxshi!"),
    ])

    # Payments
    db.add_all([
        Payment(student_id=student1.id, group_id=g_backend.id, amount=850000, month_label="2026-12", status="paid", paid_at=datetime.utcnow()),
        Payment(student_id=student1.id, group_id=g_ielts.id, amount=650000, month_label="2026-12", status="pending", paid_at=None),
        Payment(student_id=student2.id, group_id=g_backend.id, amount=850000, month_label="2026-12", status="paid", paid_at=datetime.utcnow()),
    ])

    # Initial PDP Coins history
    db.add_all([
        CoinTransaction(student_id=student1.id, teacher_id=teacher1.id, group_id=g_backend.id, amount=70, reason="Uy vazifasini o'z vaqtida topshirgani uchun"),
        CoinTransaction(student_id=student1.id, teacher_id=teacher1.id, group_id=g_backend.id, amount=50, reason="Darsda faol qatnashgani uchun"),
        CoinTransaction(student_id=student2.id, teacher_id=teacher1.id, group_id=g_backend.id, amount=145, reason="Loyihani a'lo himoya qilgani uchun"),
    ])

    await db.commit()
