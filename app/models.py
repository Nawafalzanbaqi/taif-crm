"""نماذج قاعدة البيانات لنظام طيف CRM."""
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import JSON, Column
from sqlmodel import Field, Relationship, SQLModel


# ---------- التعدادات (Enums) ----------

class WebsiteStatus(str, Enum):
    """حالة الموقع الإلكتروني الحالي للعميل."""
    none = "none"      # لا يوجد موقع
    basic = "basic"    # موقع بدائي (صفحة بسيطة / دليل)
    real = "real"      # موقع حقيقي متكامل


class LeadStage(str, Enum):
    """مرحلة العميل المحتمل في مسار البيع."""
    new = "new"
    qualified = "qualified"
    site_built = "site_built"
    contacted = "contacted"
    replied = "replied"
    negotiating = "negotiating"
    won = "won"
    lost = "lost"


class InteractionType(str, Enum):
    whatsapp = "whatsapp"
    call = "call"
    meeting = "meeting"
    note = "note"


class InteractionDirection(str, Enum):
    out = "out"  # صادر منّا
    inbound = "in"  # وارد من العميل


class SiteStatus(str, Enum):
    draft = "draft"
    approved = "approved"
    published = "published"


# ---------- الجداول ----------

class Lead(SQLModel, table=True):
    """عميل محتمل (نشاط تجاري قد يحتاج موقعاً)."""
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    sector: str | None = Field(default=None, index=True)  # مقاولات / ديكور / عيادة ...
    district: str | None = None  # الحي
    city: str | None = Field(default=None, index=True)
    phone: str | None = None  # رقم واتساب
    maps_url: str | None = None
    rating: float | None = None
    reviews_count: int | None = None
    has_website: WebsiteStatus = Field(default=WebsiteStatus.none)
    website_url: str | None = None
    photos_quality: int = Field(default=0, ge=0, le=3)  # جودة الصور 0-3
    decision_maker_name: str | None = None  # اسم صاحب القرار
    source: str | None = None  # مصدر العميل (خرائط جوجل / إحالة ...)
    notes: str | None = None
    reviews_text: str | None = None  # نص المراجعات المنسوخ يدوياً من خرائط جوجل
    competitors: str | None = None  # أسماء منافسين في حيّه لديهم مواقع (مفصولة بفواصل)
    score: int = Field(default=0, index=True)  # درجة الأولوية (محسوبة)
    stage: LeadStage = Field(default=LeadStage.new, index=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    interactions: list["Interaction"] = Relationship(back_populates="lead")
    follow_ups: list["FollowUp"] = Relationship(back_populates="lead")
    pain_reports: list["PainReport"] = Relationship(back_populates="lead")
    generated_sites: list["GeneratedSite"] = Relationship(back_populates="lead")


class Interaction(SQLModel, table=True):
    """تفاعل مسجّل مع العميل (رسالة، مكالمة، اجتماع، ملاحظة)."""
    id: int | None = Field(default=None, primary_key=True)
    lead_id: int = Field(foreign_key="lead.id", index=True)
    type: InteractionType
    direction: InteractionDirection = Field(default=InteractionDirection.out)
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    lead: Lead = Relationship(back_populates="interactions")


class FollowUp(SQLModel, table=True):
    """تذكير متابعة لعميل."""
    id: int | None = Field(default=None, primary_key=True)
    lead_id: int = Field(foreign_key="lead.id", index=True)
    due_at: datetime = Field(index=True)
    reason: str
    done: bool = Field(default=False, index=True)

    lead: Lead = Relationship(back_populates="follow_ups")


class PainReport(SQLModel, table=True):
    """تقرير نقاط الألم: تحليل الوضع الرقمي للعميل وزاوية البيع."""
    id: int | None = Field(default=None, primary_key=True)
    lead_id: int = Field(foreign_key="lead.id", index=True)
    digital_status: str | None = None  # وصف الوضع الرقمي الحالي
    strengths: list = Field(default_factory=list, sa_column=Column(JSON))
    complaints: list = Field(default_factory=list, sa_column=Column(JSON))
    competitor_gap: str | None = None  # الفجوة مقارنة بالمنافسين
    pain_summary: str | None = None
    sales_angle: str | None = None  # زاوية البيع المقترحة
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    lead: Lead = Relationship(back_populates="pain_reports")


class GeneratedSite(SQLModel, table=True):
    """موقع مولَّد للعميل كعينة عرض."""
    id: int | None = Field(default=None, primary_key=True)
    lead_id: int = Field(foreign_key="lead.id", index=True)
    template_name: str
    file_path: str
    live_url: str | None = None
    status: SiteStatus = Field(default=SiteStatus.draft)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    lead: Lead = Relationship(back_populates="generated_sites")


class MessageTemplate(SQLModel, table=True):
    """قالب رسالة تواصل، يدعم متغيرات مثل {name} و{link} و{rating}."""
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    channel: str  # whatsapp / sms / email ...
    body: str
    variant: str | None = None  # نسخة A/B للاختبار
