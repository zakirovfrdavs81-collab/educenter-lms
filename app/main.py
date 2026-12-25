from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import create_access_token, get_current_user, hash_password, require_roles, verify_password
from app.config import settings
from app.database import AsyncSessionLocal, get_db, init_db
from app.models import Attendance, CoinTransaction, Course, Enrollment, Grade, Group, ParentStudent, Payment, User
from app.notifier import notify_attendance, notify_coins, notify_grade
from app.schemas import (
    AttendanceMark,
    CoinAward,
    CourseCreate,
    EnrollRequest,
    GradeCreate,
    GroupCreate,
    LinkParentRequest,
    LoginRequest,
    PaymentCreate,
    TelegramAuthRequest,
    UserCreate,
)
from app.seed import seed_demo_data
from app.telegram_auth import verify_telegram_webapp_data

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="O'quv markazi boshqaruv tizimi (Menejer, Admin, O'qituvchi, O'quvchi, Ota-ona) + Telegram Web App",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "phone": user.phone,
        "role": user.role,
        "telegram_id": user.telegram_id,
        "coins": user.coins,
    }


@app.get("/", include_in_schema=False)
async def serve_webapp():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return {"message": "PDP Junior ishlamoqda. Swagger: /docs"}
    return FileResponse(str(index_file))


@app.get("/api/health")
async def health():
    return {"status": "ok", "app": settings.APP_NAME}


# -------------------- AUTH --------------------
@app.post("/api/auth/login")
async def login(data: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.phone == data.phone.strip()))
    user = result.scalar_one_or_none()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telefon raqam yoki parol noto'g'ri")
    token = create_access_token(user.id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}


@app.post("/api/auth/telegram")
async def telegram_login(data: TelegramAuthRequest, db: AsyncSession = Depends(get_db)):
    tg_user = verify_telegram_webapp_data(data.init_data, settings.BOT_TOKEN)
    if not tg_user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Telegram ma'lumotlari tasdiqlanmadi")

    tg_id = int(tg_user["id"])
    result = await db.execute(select(User).where(User.telegram_id == tg_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Telegram hisobingiz tizimga bog'lanmagan. Avval telefon va parol bilan kiring.",
        )
    token = create_access_token(user.id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": serialize_user(user)}


@app.get("/api/auth/me")
async def get_me(user: User = Depends(get_current_user)):
    return serialize_user(user)


# -------------------- PUBLIC COURSES --------------------
@app.get("/api/courses")
async def list_courses(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Course).order_by(Course.id))
    courses = result.scalars().all()
    return [
        {
            "id": c.id,
            "title": c.title,
            "description": c.description,
            "monthly_price": c.monthly_price,
            "duration_months": c.duration_months,
        }
        for c in courses
    ]


# -------------------- MANAGER --------------------
@app.get("/api/manager/overview")
async def manager_overview(_: User = Depends(require_roles("manager")), db: AsyncSession = Depends(get_db)):
    roles_count = {}
    for role in ("manager", "admin", "teacher", "student", "parent"):
        cnt = await db.scalar(select(func.count(User.id)).where(User.role == role))
        roles_count[role] = cnt or 0

    courses = (await db.execute(select(Course).order_by(Course.id))).scalars().all()
    groups = (await db.execute(select(Group))).scalars().all()
    payments = (await db.execute(select(Payment))).scalars().all()
    enrollments = (await db.execute(select(Enrollment))).scalars().all()
    admins = (await db.execute(select(User).where(User.role == "admin").order_by(User.id.desc()))).scalars().all()

    group_course = {g.id: g.course_id for g in groups}
    course_stats = {
        c.id: {"id": c.id, "title": c.title, "monthly_price": c.monthly_price, "students": 0, "paid_sum": 0}
        for c in courses
    }
    for e in enrollments:
        cid = group_course.get(e.group_id)
        if cid in course_stats:
            course_stats[cid]["students"] += 1
    for p in payments:
        if p.status == "paid":
            cid = group_course.get(p.group_id)
            if cid in course_stats:
                course_stats[cid]["paid_sum"] += p.amount

    paid_sum = sum(p.amount for p in payments if p.status == "paid")
    pending_sum = sum(p.amount for p in payments if p.status != "paid")

    return {
        "users": roles_count,
        "courses_count": len(courses),
        "groups_count": len(groups),
        "paid_total": paid_sum,
        "pending_total": pending_sum,
        "courses_breakdown": list(course_stats.values()),
        "admins": [serialize_user(a) for a in admins],
    }


@app.delete("/api/manager/users/{user_id}")
async def manager_delete_user(
    user_id: int,
    current_user: User = Depends(require_roles("manager")),
    db: AsyncSession = Depends(get_db),
):
    if user_id == current_user.id:
        raise HTTPException(status_code=400, detail="O'zingizni o'chira olmaysiz")
    target = await db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Foydalanuvchi topilmadi")
    await db.delete(target)
    await db.commit()
    return {"message": "Foydalanuvchi o'chirildi"}


# -------------------- ADMIN --------------------
@app.get("/api/admin/overview")
async def admin_overview(_: User = Depends(require_roles("admin", "manager")), db: AsyncSession = Depends(get_db)):
    roles_count = {}
    for role in ("admin", "teacher", "student", "parent"):
        cnt = await db.scalar(select(func.count(User.id)).where(User.role == role))
        roles_count[role] = cnt or 0

    courses_count = await db.scalar(select(func.count(Course.id))) or 0
    groups_count = await db.scalar(select(func.count(Group.id))) or 0
    paid_sum = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "paid")) or 0
    pending_sum = await db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status != "paid")) or 0

    return {
        "users": roles_count,
        "courses_count": courses_count,
        "groups_count": groups_count,
        "paid_total": paid_sum,
        "pending_total": pending_sum,
    }


@app.get("/api/admin/users")
async def admin_list_users(
    role: str | None = Query(default=None),
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(User).order_by(User.id.desc())
    if role:
        stmt = stmt.where(User.role == role)
    users = (await db.execute(stmt)).scalars().all()
    return [serialize_user(u) for u in users]


@app.post("/api/admin/users", status_code=status.HTTP_201_CREATED)
async def admin_create_user(
    data: UserCreate,
    current_user: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    if data.role in ("admin", "manager") and current_user.role != "manager":
        raise HTTPException(status_code=403, detail="Admin yoki Menejer qo'shish faqat Menejerga ruxsat etilgan")
    existing = await db.execute(select(User).where(User.phone == data.phone.strip()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Bu telefon raqam allaqachon ro'yxatdan o'tgan")

    user = User(
        full_name=data.full_name.strip(),
        phone=data.phone.strip(),
        password_hash=hash_password(data.password),
        role=data.role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return serialize_user(user)


@app.post("/api/admin/link-parent")
async def admin_link_parent(
    data: LinkParentRequest,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    parent = await db.get(User, data.parent_id)
    student = await db.get(User, data.student_id)
    if not parent or parent.role != "parent":
        raise HTTPException(status_code=400, detail="Ota-ona topilmadi")
    if not student or student.role != "student":
        raise HTTPException(status_code=400, detail="O'quvchi topilmadi")

    existing = await db.execute(
        select(ParentStudent).where(
            ParentStudent.parent_id == data.parent_id,
            ParentStudent.student_id == data.student_id,
        )
    )
    if not existing.scalar_one_or_none():
        db.add(ParentStudent(parent_id=data.parent_id, student_id=data.student_id))
        await db.commit()
    return {"message": "Ota-ona va o'quvchi bog'landi"}


@app.post("/api/admin/courses", status_code=status.HTTP_201_CREATED)
async def admin_create_course(
    data: CourseCreate,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    course = Course(
        title=data.title.strip(),
        description=data.description.strip(),
        monthly_price=data.monthly_price,
        duration_months=data.duration_months,
    )
    db.add(course)
    await db.commit()
    await db.refresh(course)
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "monthly_price": course.monthly_price,
        "duration_months": course.duration_months,
    }


@app.get("/api/admin/groups")
async def admin_list_groups(_: User = Depends(require_roles("admin", "manager")), db: AsyncSession = Depends(get_db)):
    groups = (await db.execute(select(Group).order_by(Group.id))).scalars().all()
    courses = {c.id: c.title for c in (await db.execute(select(Course))).scalars().all()}
    teachers = {u.id: u.full_name for u in (await db.execute(select(User).where(User.role == "teacher"))).scalars().all()}

    out = []
    for g in groups:
        cnt = await db.scalar(select(func.count(Enrollment.id)).where(Enrollment.group_id == g.id)) or 0
        out.append({
            "id": g.id,
            "name": g.name,
            "course_id": g.course_id,
            "course_title": courses.get(g.course_id, ""),
            "teacher_id": g.teacher_id,
            "teacher_name": teachers.get(g.teacher_id, "Tayinlanmagan"),
            "schedule_text": g.schedule_text,
            "room": g.room,
            "students_count": cnt,
        })
    return out


@app.post("/api/admin/groups", status_code=status.HTTP_201_CREATED)
async def admin_create_group(
    data: GroupCreate,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    group = Group(
        name=data.name.strip(),
        course_id=data.course_id,
        teacher_id=data.teacher_id,
        schedule_text=data.schedule_text,
        room=data.room,
    )
    db.add(group)
    await db.commit()
    await db.refresh(group)
    return {"id": group.id, "name": group.name, "course_id": group.course_id}


@app.post("/api/admin/enroll")
async def admin_enroll_student(
    data: EnrollRequest,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    student = await db.get(User, data.student_id)
    group = await db.get(Group, data.group_id)
    if not student or student.role != "student":
        raise HTTPException(status_code=400, detail="O'quvchi topilmadi")
    if not group:
        raise HTTPException(status_code=400, detail="Guruh topilmadi")

    existing = await db.execute(
        select(Enrollment).where(Enrollment.student_id == data.student_id, Enrollment.group_id == data.group_id)
    )
    if not existing.scalar_one_or_none():
        db.add(Enrollment(student_id=data.student_id, group_id=data.group_id))
        await db.commit()
    return {"message": "O'quvchi guruhga qo'shildi"}


@app.get("/api/admin/payments")
async def admin_list_payments(_: User = Depends(require_roles("admin", "manager")), db: AsyncSession = Depends(get_db)):
    payments = (await db.execute(select(Payment).order_by(Payment.id.desc()))).scalars().all()
    users = {u.id: u.full_name for u in (await db.execute(select(User))).scalars().all()}
    groups = {g.id: g.name for g in (await db.execute(select(Group))).scalars().all()}
    return [
        {
            "id": p.id,
            "student_id": p.student_id,
            "student_name": users.get(p.student_id, ""),
            "group_id": p.group_id,
            "group_name": groups.get(p.group_id, ""),
            "amount": p.amount,
            "month_label": p.month_label,
            "status": p.status,
            "paid_at": p.paid_at.isoformat() if p.paid_at else None,
        }
        for p in payments
    ]


@app.post("/api/admin/payments", status_code=status.HTTP_201_CREATED)
async def admin_create_payment(
    data: PaymentCreate,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    payment = Payment(
        student_id=data.student_id,
        group_id=data.group_id,
        amount=data.amount,
        month_label=data.month_label,
        status=data.status,
        paid_at=datetime.utcnow() if data.status == "paid" else None,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)
    return {"id": payment.id, "status": payment.status}


@app.patch("/api/admin/payments/{payment_id}/pay")
async def admin_mark_paid(
    payment_id: int,
    _: User = Depends(require_roles("admin", "manager")),
    db: AsyncSession = Depends(get_db),
):
    payment = await db.get(Payment, payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail="To'lov topilmadi")
    payment.status = "paid"
    payment.paid_at = datetime.utcnow()
    await db.commit()
    return {"id": payment.id, "status": payment.status}


# -------------------- TEACHER --------------------
@app.get("/api/teacher/groups")
async def teacher_groups(user: User = Depends(require_roles("teacher", "admin", "manager")), db: AsyncSession = Depends(get_db)):
    stmt = select(Group).order_by(Group.id)
    if user.role == "teacher":
        stmt = stmt.where(Group.teacher_id == user.id)
    groups = (await db.execute(stmt)).scalars().all()
    courses = {c.id: c.title for c in (await db.execute(select(Course))).scalars().all()}
    result = []
    for g in groups:
        cnt = await db.scalar(select(func.count(Enrollment.id)).where(Enrollment.group_id == g.id)) or 0
        result.append({
            "id": g.id,
            "name": g.name,
            "course_title": courses.get(g.course_id, ""),
            "schedule_text": g.schedule_text,
            "room": g.room,
            "students_count": cnt,
        })
    return result


@app.get("/api/teacher/groups/{group_id}/students")
async def teacher_group_students(
    group_id: int,
    target_date: date = Query(default_factory=date.today),
    user: User = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
):
    group = await db.get(Group, group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Guruh topilmadi")
    if user.role == "teacher" and group.teacher_id != user.id:
        raise HTTPException(status_code=403, detail="Bu guruh sizga biriktirilmagan")

    enrollments = (await db.execute(select(Enrollment).where(Enrollment.group_id == group_id))).scalars().all()
    student_ids = [e.student_id for e in enrollments]
    if not student_ids:
        return []

    students = (await db.execute(select(User).where(User.id.in_(student_ids)))).scalars().all()
    attendances = (
        await db.execute(
            select(Attendance).where(Attendance.group_id == group_id, Attendance.date == target_date)
        )
    ).scalars().all()
    att_map = {a.student_id: a.status for a in attendances}

    grades = (
        await db.execute(select(Grade).where(Grade.group_id == group_id, Grade.student_id.in_(student_ids)))
    ).scalars().all()
    grade_map: dict[int, list[int]] = {}
    for gr in grades:
        grade_map.setdefault(gr.student_id, []).append(gr.score)

    return [
        {
            "id": s.id,
            "full_name": s.full_name,
            "phone": s.phone,
            "today_status": att_map.get(s.id, "unmarked"),
            "avg_score": round(sum(grade_map[s.id]) / len(grade_map[s.id]), 1) if s.id in grade_map else None,
            "coins": s.coins,
        }
        for s in students
    ]


@app.post("/api/teacher/attendance")
async def teacher_mark_attendance(
    data: AttendanceMark,
    user: User = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
):
    group = await db.get(Group, data.group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Guruh topilmadi")
    if user.role == "teacher" and group.teacher_id != user.id:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")

    existing = (
        await db.execute(
            select(Attendance).where(
                Attendance.group_id == data.group_id,
                Attendance.student_id == data.student_id,
                Attendance.date == data.date,
            )
        )
    ).scalar_one_or_none()

    if existing:
        existing.status = data.status
        existing.note = data.note
    else:
        db.add(
            Attendance(
                group_id=data.group_id,
                student_id=data.student_id,
                date=data.date,
                status=data.status,
                note=data.note,
            )
        )
    await db.commit()
    await notify_attendance(db, data.group_id, data.student_id, data.status, data.date.isoformat())
    return {"message": "Davomat saqlandi", "status": data.status}


@app.post("/api/teacher/grades", status_code=status.HTTP_201_CREATED)
async def teacher_add_grade(
    data: GradeCreate,
    user: User = Depends(require_roles("teacher", "admin")),
    db: AsyncSession = Depends(get_db),
):
    group = await db.get(Group, data.group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Guruh topilmadi")
    if user.role == "teacher" and group.teacher_id != user.id:
        raise HTTPException(status_code=403, detail="Ruxsat yo'q")

    grade = Grade(
        group_id=data.group_id,
        student_id=data.student_id,
        title=data.title.strip(),
        score=data.score,
        comment=data.comment.strip(),
    )
    db.add(grade)
    await db.commit()
    await db.refresh(grade)
    await notify_grade(db, data.group_id, data.student_id, grade.title, grade.score, grade.comment)
    return {"id": grade.id, "score": grade.score, "title": grade.title}


@app.post("/api/teacher/coins", status_code=status.HTTP_201_CREATED)
async def teacher_award_coins(
    data: CoinAward,
    user: User = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
):
    group = await db.get(Group, data.group_id)
    if not group:
        raise HTTPException(status_code=404, detail="Guruh topilmadi")
    if group.teacher_id != user.id:
        raise HTTPException(status_code=403, detail="Bu guruh sizga biriktirilmagan")

    student = await db.get(User, data.student_id)
    if not student or student.role != "student":
        raise HTTPException(status_code=404, detail="O'quvchi topilmadi")

    enrolled = await db.scalar(
        select(Enrollment.id).where(
            Enrollment.group_id == data.group_id,
            Enrollment.student_id == data.student_id,
        )
    )
    if not enrolled:
        raise HTTPException(status_code=400, detail="O'quvchi bu guruhga yozilmagan")

    student.coins = max(0, student.coins + data.amount)
    db.add(
        CoinTransaction(
            student_id=student.id,
            teacher_id=user.id,
            group_id=group.id,
            amount=data.amount,
            reason=data.reason.strip(),
        )
    )
    await db.commit()
    await db.refresh(student)
    await notify_coins(db, group.id, student.id, data.amount, data.reason.strip(), student.coins)
    return {"message": "PDP Coin yangilandi", "coins": student.coins, "amount": data.amount}


@app.get("/api/teacher/overview")
async def teacher_overview(
    user: User = Depends(require_roles("teacher")),
    db: AsyncSession = Depends(get_db),
):
    groups = (await db.execute(select(Group).where(Group.teacher_id == user.id).order_by(Group.id))).scalars().all()
    group_ids = [g.id for g in groups]

    student_ids = set()
    attendance_count = 0
    grade_count = 0
    if group_ids:
        enrollments = (await db.execute(select(Enrollment).where(Enrollment.group_id.in_(group_ids)))).scalars().all()
        student_ids = {e.student_id for e in enrollments}
        attendance_count = await db.scalar(
            select(func.count(Attendance.id)).where(Attendance.group_id.in_(group_ids))
        ) or 0
        grade_count = await db.scalar(
            select(func.count(Grade.id)).where(Grade.group_id.in_(group_ids))
        ) or 0

    return {
        "teacher": serialize_user(user),
        "groups_count": len(groups),
        "students_count": len(student_ids),
        "attendance_records": attendance_count,
        "grade_records": grade_count,
        "groups": [
            {
                "id": g.id,
                "name": g.name,
                "schedule_text": g.schedule_text,
                "room": g.room,
            }
            for g in groups
        ],
    }


# -------------------- STUDENT & PARENT HELPERS --------------------
async def build_student_report(student: User, db: AsyncSession) -> dict:
    enrollments = (await db.execute(select(Enrollment).where(Enrollment.student_id == student.id))).scalars().all()
    group_ids = [e.group_id for e in enrollments]

    groups_data = []
    if group_ids:
        groups = (await db.execute(select(Group).where(Group.id.in_(group_ids)))).scalars().all()
        courses = {c.id: c for c in (await db.execute(select(Course))).scalars().all()}
        teachers = {u.id: u.full_name for u in (await db.execute(select(User).where(User.role == "teacher"))).scalars().all()}
        for g in groups:
            c = courses.get(g.course_id)
            groups_data.append({
                "id": g.id,
                "name": g.name,
                "course_title": c.title if c else "",
                "teacher_name": teachers.get(g.teacher_id, ""),
                "schedule_text": g.schedule_text,
                "room": g.room,
            })

    group_name_map = {g["id"]: g["name"] for g in groups_data}

    attendances = (
        await db.execute(
            select(Attendance).where(Attendance.student_id == student.id).order_by(Attendance.date.desc()).limit(20)
        )
    ).scalars().all()
    present_cnt = sum(1 for a in attendances if a.status == "present")
    att_rate = round((present_cnt / len(attendances)) * 100) if attendances else 100

    grades = (
        await db.execute(select(Grade).where(Grade.student_id == student.id).order_by(Grade.created_at.desc()).limit(20))
    ).scalars().all()
    avg_grade = round(sum(g.score for g in grades) / len(grades), 1) if grades else None

    payments = (
        await db.execute(select(Payment).where(Payment.student_id == student.id).order_by(Payment.id.desc()))
    ).scalars().all()

    coin_transactions = (
        await db.execute(
            select(CoinTransaction)
            .where(CoinTransaction.student_id == student.id)
            .order_by(CoinTransaction.created_at.desc())
            .limit(20)
        )
    ).scalars().all()

    return {
        "student": serialize_user(student),
        "coins": student.coins,
        "coin_transactions": [
            {
                "amount": tx.amount,
                "reason": tx.reason,
                "created_at": tx.created_at.strftime("%Y-%m-%d %H:%M"),
                "group_name": group_name_map.get(tx.group_id, ""),
            }
            for tx in coin_transactions
        ],
        "groups": groups_data,
        "attendance_rate": att_rate,
        "attendances": [
            {
                "date": a.date.isoformat(),
                "group_name": group_name_map.get(a.group_id, ""),
                "status": a.status,
                "note": a.note,
            }
            for a in attendances
        ],
        "average_grade": avg_grade,
        "grades": [
            {
                "id": g.id,
                "group_name": group_name_map.get(g.group_id, ""),
                "title": g.title,
                "score": g.score,
                "comment": g.comment,
                "created_at": g.created_at.strftime("%Y-%m-%d"),
            }
            for g in grades
        ],
        "payments": [
            {
                "id": p.id,
                "group_name": group_name_map.get(p.group_id, ""),
                "amount": p.amount,
                "month_label": p.month_label,
                "status": p.status,
            }
            for p in payments
        ],
    }


@app.get("/api/student/dashboard")
async def student_dashboard(user: User = Depends(require_roles("student")), db: AsyncSession = Depends(get_db)):
    return await build_student_report(user, db)


@app.get("/api/parent/dashboard")
async def parent_dashboard(user: User = Depends(require_roles("parent")), db: AsyncSession = Depends(get_db)):
    links = (await db.execute(select(ParentStudent).where(ParentStudent.parent_id == user.id))).scalars().all()
    student_ids = [l.student_id for l in links]
    if not student_ids:
        return {"parent": serialize_user(user), "children": []}

    students = (await db.execute(select(User).where(User.id.in_(student_ids)))).scalars().all()
    children_reports = [await build_student_report(s, db) for s in students]
    return {"parent": serialize_user(user), "children": children_reports}
