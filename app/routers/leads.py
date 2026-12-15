"""وحدة إدارة العملاء المحتملين: عرض، إضافة، تعديل، استيراد CSV، وتغيير المراحل."""
import csv
import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlmodel import Session, select

from app.database import get_session
from app.models import (
    Interaction,
    InteractionDirection,
    InteractionType,
    Lead,
    LeadStage,
    PainReport,
    WebsiteStatus,
)
from app.services.pain_analyzer import analyze_pain
from app.services.scoring import GENERATION_THRESHOLD, compute_score
from app.templating import STAGE_LABELS, templates

router = APIRouter(prefix="/leads")

# أعمدة ملف الاستيراد المتوقعة
CSV_COLUMNS = [
    "name", "district", "phone", "rating", "reviews_count",
    "maps_url", "has_website", "photos_quality",
]


def _get_lead_or_404(session: Session, lead_id: int) -> Lead:
    lead = session.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="العميل غير موجود")
    return lead


def _clean(value: str | None) -> str | None:
    """تحويل الحقول الفارغة إلى None."""
    value = (value or "").strip()
    return value or None


def _parse_website(value: str | None) -> WebsiteStatus:
    try:
        return WebsiteStatus((value or "").strip())
    except ValueError:
        return WebsiteStatus.none


def _apply_form(
    lead: Lead,
    name: str,
    sector: str,
    district: str,
    city: str,
    phone: str,
    maps_url: str,
    rating: str,
    reviews_count: str,
    has_website: str,
    website_url: str,
    photos_quality: str,
    decision_maker_name: str,
    source: str,
    notes: str,
) -> None:
    lead.name = name.strip()
    lead.sector = _clean(sector)
    lead.district = _clean(district)
    lead.city = _clean(city)
    lead.phone = _clean(phone)
    lead.maps_url = _clean(maps_url)
    lead.rating = float(rating) if _clean(rating) else None
    lead.reviews_count = int(reviews_count) if _clean(reviews_count) else None
    lead.has_website = _parse_website(has_website)
    lead.website_url = _clean(website_url)
    lead.photos_quality = max(0, min(int(photos_quality or 0), 3))
    lead.decision_maker_name = _clean(decision_maker_name)
    lead.source = _clean(source)
    lead.notes = _clean(notes)
    lead.score = compute_score(lead)
    lead.updated_at = datetime.now(timezone.utc)


# ---------- قائمة العملاء ----------

@router.get("", response_class=HTMLResponse)
def list_leads(
    request: Request,
    q: str = "",
    stage: str = "",
    sector: str = "",
    district: str = "",
    session: Session = Depends(get_session),
):
    stmt = select(Lead)
    if q.strip():
        stmt = stmt.where(Lead.name.contains(q.strip()))
    if stage:
        stmt = stmt.where(Lead.stage == stage)
    if sector:
        stmt = stmt.where(Lead.sector == sector)
    if district:
        stmt = stmt.where(Lead.district == district)
    leads = session.exec(stmt.order_by(Lead.score.desc(), Lead.created_at.desc())).all()

    sectors = sorted(v for v in session.exec(select(Lead.sector).distinct()).all() if v)
    districts = sorted(v for v in session.exec(select(Lead.district).distinct()).all() if v)

    return templates.TemplateResponse(
        request=request,
        name="leads/list.html",
        context={
            "leads": leads,
            "sectors": sectors,
            "districts": districts,
            "q": q,
            "stage": stage,
            "sector": sector,
            "district": district,
        },
    )


# ---------- إضافة عميل ----------

@router.get("/new", response_class=HTMLResponse)
def new_lead_form(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="leads/form.html",
        context={"lead": None, "action": "/leads/new", "title": "إضافة عميل محتمل"},
    )


@router.post("/new")
def create_lead(
    name: str = Form(...),
    sector: str = Form(""),
    district: str = Form(""),
    city: str = Form(""),
    phone: str = Form(""),
    maps_url: str = Form(""),
    rating: str = Form(""),
    reviews_count: str = Form(""),
    has_website: str = Form("none"),
    website_url: str = Form(""),
    photos_quality: str = Form("0"),
    decision_maker_name: str = Form(""),
    source: str = Form(""),
    notes: str = Form(""),
    session: Session = Depends(get_session),
):
    lead = Lead(name=name.strip())
    _apply_form(
        lead, name, sector, district, city, phone, maps_url, rating,
        reviews_count, has_website, website_url, photos_quality,
        decision_maker_name, source, notes,
    )
    session.add(lead)
    session.commit()
    session.refresh(lead)
    return RedirectResponse(f"/leads/{lead.id}", status_code=303)


# ---------- استيراد CSV ----------

@router.get("/import", response_class=HTMLResponse)
def import_form(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="leads/import.html",
        context={"columns": CSV_COLUMNS, "result": None},
    )


@router.post("/import", response_class=HTMLResponse)
async def import_csv(
    request: Request,
    file: UploadFile,
    session: Session = Depends(get_session),
):
    raw = await file.read()
    text = raw.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))

    added = 0
    errors: list[str] = []
    for line_no, row in enumerate(reader, start=2):
        name = (row.get("name") or "").strip()
        if not name:
            errors.append(f"السطر {line_no}: حقل name فارغ — تم تخطيه.")
            continue
        try:
            rating_raw = (row.get("rating") or "").strip()
            reviews_raw = (row.get("reviews_count") or "").strip()
            photos_raw = (row.get("photos_quality") or "0").strip()
            lead = Lead(
                name=name,
                district=_clean(row.get("district")),
                phone=_clean(row.get("phone")),
                rating=float(rating_raw) if rating_raw else None,
                reviews_count=int(reviews_raw) if reviews_raw else None,
                maps_url=_clean(row.get("maps_url")),
                has_website=_parse_website(row.get("has_website")),
                photos_quality=max(0, min(int(photos_raw or 0), 3)),
                source="استيراد CSV",
            )
        except ValueError:
            errors.append(f"السطر {line_no}: قيمة رقمية غير صالحة — تم تخطيه.")
            continue
        lead.score = compute_score(lead)
        session.add(lead)
        added += 1
    session.commit()

    return templates.TemplateResponse(
        request=request,
        name="leads/import.html",
        context={
            "columns": CSV_COLUMNS,
            "result": {"added": added, "errors": errors},
        },
    )


# ---------- صفحة العميل ----------

@router.get("/{lead_id}", response_class=HTMLResponse)
def lead_detail(
    request: Request,
    lead_id: int,
    msg: str = "",
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    return templates.TemplateResponse(
        request=request,
        name="leads/detail.html",
        context={
            "lead": lead,
            "msg": msg,
            "interactions": sorted(lead.interactions, key=lambda i: i.created_at, reverse=True),
            "follow_ups": sorted(lead.follow_ups, key=lambda f: f.due_at),
            "pain_report": max(lead.pain_reports, key=lambda p: p.created_at) if lead.pain_reports else None,
            "generated_sites": sorted(lead.generated_sites, key=lambda s: s.created_at, reverse=True),
            "stages": list(LeadStage),
        },
    )


# ---------- تعديل عميل ----------

@router.get("/{lead_id}/edit", response_class=HTMLResponse)
def edit_lead_form(
    request: Request,
    lead_id: int,
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    return templates.TemplateResponse(
        request=request,
        name="leads/form.html",
        context={"lead": lead, "action": f"/leads/{lead.id}/edit", "title": f"تعديل: {lead.name}"},
    )


@router.post("/{lead_id}/edit")
def update_lead(
    lead_id: int,
    name: str = Form(...),
    sector: str = Form(""),
    district: str = Form(""),
    city: str = Form(""),
    phone: str = Form(""),
    maps_url: str = Form(""),
    rating: str = Form(""),
    reviews_count: str = Form(""),
    has_website: str = Form("none"),
    website_url: str = Form(""),
    photos_quality: str = Form("0"),
    decision_maker_name: str = Form(""),
    source: str = Form(""),
    notes: str = Form(""),
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    _apply_form(
        lead, name, sector, district, city, phone, maps_url, rating,
        reviews_count, has_website, website_url, photos_quality,
        decision_maker_name, source, notes,
    )
    session.add(lead)
    session.commit()
    return RedirectResponse(f"/leads/{lead.id}", status_code=303)


# ---------- تغيير المرحلة ----------

@router.post("/{lead_id}/stage")
def change_stage(
    lead_id: int,
    stage: str = Form(...),
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    try:
        new_stage = LeadStage(stage)
    except ValueError:
        raise HTTPException(status_code=400, detail="مرحلة غير معروفة")

    if new_stage != lead.stage:
        session.add(Interaction(
            lead_id=lead.id,
            type=InteractionType.note,
            direction=InteractionDirection.out,
            content=f"تغيير المرحلة: {STAGE_LABELS[lead.stage.value]} ← {STAGE_LABELS[new_stage.value]}",
        ))
        lead.stage = new_stage
        lead.score = compute_score(lead)
        lead.updated_at = datetime.now(timezone.utc)
        session.add(lead)
        session.commit()
    return RedirectResponse(f"/leads/{lead.id}", status_code=303)


# ---------- إضافة تفاعل يدوي ----------

@router.post("/{lead_id}/interactions")
def add_interaction(
    lead_id: int,
    type: str = Form(...),
    direction: str = Form("out"),
    content: str = Form(...),
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    session.add(Interaction(
        lead_id=lead.id,
        type=InteractionType(type),
        direction=InteractionDirection(direction),
        content=content.strip(),
    ))
    lead.updated_at = datetime.now(timezone.utc)
    session.add(lead)
    session.commit()
    return RedirectResponse(f"/leads/{lead.id}", status_code=303)


# ---------- تقرير الألم ----------

@router.get("/{lead_id}/pain", response_class=HTMLResponse)
def pain_report_page(
    request: Request,
    lead_id: int,
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    report = max(lead.pain_reports, key=lambda p: p.created_at) if lead.pain_reports else None
    return templates.TemplateResponse(
        request=request,
        name="leads/pain.html",
        context={"lead": lead, "report": report},
    )


@router.post("/{lead_id}/pain/analyze")
def analyze_lead_pain(
    lead_id: int,
    reviews_text: str | None = Form(None),
    competitors: str | None = Form(None),
    session: Session = Depends(get_session),
):
    """تشغيل التحليل. الحقول اختيارية: زر «إعادة التحليل» لا يرسلها
    فيُعاد التحليل على المدخلات المخزنة، بينما نموذج صفحة العميل يرسلها فتُحدَّث."""
    lead = _get_lead_or_404(session, lead_id)
    if reviews_text is not None:
        lead.reviews_text = reviews_text.strip() or None
    if competitors is not None:
        lead.competitors = competitors.strip() or None

    report = PainReport(lead_id=lead.id, **analyze_pain(lead))
    session.add(report)
    lead.updated_at = datetime.now(timezone.utc)
    lead.score = compute_score(lead)
    session.add(lead)
    session.commit()
    return RedirectResponse(f"/leads/{lead.id}/pain", status_code=303)


# ---------- توليد موقع (القاعدة: 70+ أو تجاوز يدوي مؤكَّد) ----------

@router.post("/{lead_id}/generate-site")
def generate_site(
    lead_id: int,
    override: str = Form(""),
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    if lead.score < GENERATION_THRESHOLD and override != "1":
        return RedirectResponse(
            f"/leads/{lead.id}?msg=رُفض التوليد: الدرجة أقل من {GENERATION_THRESHOLD} ولم يُؤكَّد التجاوز اليدوي.",
            status_code=303,
        )

    if lead.score < GENERATION_THRESHOLD:
        session.add(Interaction(
            lead_id=lead.id,
            type=InteractionType.note,
            direction=InteractionDirection.out,
            content="فتح مولّد المواقع بتجاوز يدوي رغم أن الدرجة أقل من الحد.",
        ))
        session.commit()
    return RedirectResponse(f"/leads/{lead.id}/generate", status_code=303)
