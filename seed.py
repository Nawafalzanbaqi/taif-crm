"""إدخال بيانات تجريبية: عميل واحد للاختبار.

التشغيل من جذر المشروع:
    python seed.py
"""
import sys

from sqlmodel import Session, select

# كونسول ويندوز قد يستخدم ترميزاً لا يدعم العربية
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8")

from app.database import engine, init_db
from app.models import Lead, LeadStage, WebsiteStatus
from app.services.scoring import compute_score


def seed() -> None:
    init_db()
    with Session(engine) as session:
        existing = session.exec(
            select(Lead).where(Lead.name == "شركة الديكور النموذجية (مثال)")
        ).first()
        if existing:
            print(f"العميل التجريبي موجود مسبقاً (id={existing.id}) — لم يُضف شيء.")
            return

        lead = Lead(
            name="شركة الديكور النموذجية (مثال)",
            sector="ديكور",
            district="حي المثال",
            city="جدة",
            phone="966500000000",
            rating=4.9,
            reviews_count=10,
            has_website=WebsiteStatus.basic,
            photos_quality=3,
            decision_maker_name="محمد (مثال)",
            source="إدخال يدوي",
            stage=LeadStage.new,
        )
        lead.score = compute_score(lead)
        session.add(lead)
        session.commit()
        session.refresh(lead)
        print(f"تمت إضافة العميل التجريبي: {lead.name} (id={lead.id}, score={lead.score})")


if __name__ == "__main__":
    seed()
