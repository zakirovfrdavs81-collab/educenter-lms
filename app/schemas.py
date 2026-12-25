from datetime import date
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    phone: str
    password: str


class TelegramAuthRequest(BaseModel):
    init_data: str


class UserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(min_length=7, max_length=30)
    password: str = Field(min_length=4, max_length=100)
    role: str = Field(pattern="^(manager|admin|teacher|student|parent)$")


class LinkParentRequest(BaseModel):
    parent_id: int
    student_id: int


class CourseCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = ""
    monthly_price: int = Field(gt=0)
    duration_months: int = Field(gt=0, default=6)


class GroupCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    course_id: int
    teacher_id: int | None = None
    schedule_text: str = "Du-Chor-Ju | 14:00 - 16:00"
    room: str = "101-xona"


class EnrollRequest(BaseModel):
    student_id: int
    group_id: int


class AttendanceMark(BaseModel):
    group_id: int
    student_id: int
    date: date
    status: str = Field(pattern="^(present|absent|late)$")
    note: str = ""


class GradeCreate(BaseModel):
    group_id: int
    student_id: int
    title: str = Field(min_length=2, max_length=120)
    score: int = Field(ge=0, le=100)
    comment: str = ""


class CoinAward(BaseModel):
    group_id: int
    student_id: int
    amount: int = Field(ge=-100, le=100)
    reason: str = Field(min_length=2, max_length=255)


class PaymentCreate(BaseModel):
    student_id: int
    group_id: int
    amount: int = Field(gt=0)
    month_label: str = Field(min_length=4, max_length=20)
    status: str = Field(default="pending", pattern="^(paid|pending|overdue)$")
