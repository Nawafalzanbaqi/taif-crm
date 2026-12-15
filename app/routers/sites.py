"""وحدة مواقع العينات: نموذج التوليد والمعاينة، بوابة المراجعة البشرية، والنشر."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from sqlmodel import Session, select

from app.database import get_session
from app.models import (
    GeneratedSite,
    Interaction,
    InteractionDirection,
    InteractionType,
    Lead,
    SiteStatus,
)
from app.services import site_generator
from app.templating import templates

router = APIRouter()


def _get_lead_or_404(session: Session, lead_id: int) -> Lead:
    lead = session.get(Lead, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="العميل غير موجود")
    return lead


def _get_site_or_404(session: Session, site_id: int) -> GeneratedSite:
    site = session.get(GeneratedSite, site_id)
    if not site:
        raise HTTPException(status_code=404, detail="الموقع غير موجود")
    return site


def _latest_pain_report(lead: Lead):
    return max(lead.pain_reports, key=lambda p: p.created_at) if lead.pain_reports else None


def _form_to_context(
    name: str,
    district_city: str,
    phone: str,
    headline: str,
    subline: str,
    about: str,
    services: str,
    testimonials: str,
    images: str,
    accent_color: str,
) -> dict:
    return {
        "name": name.strip(),
        "district_city": district_city.strip(),
        "phone": phone.strip(),
        "headline": headline.strip(),
        "subline": subline.strip(),
        "about": about.strip(),
        "services": site_generator.parse_services(services),
        "testimonials": site_generator.parse_testimonials(testimonials),
        "images": site_generator.parse_images(images),
        "accent_color": accent_color.strip() or site_generator.DEFAULT_ACCENT,
    }


# ---------- نموذج التوليد ----------

@router.get("/leads/{lead_id}/generate", response_class=HTMLResponse)
def generate_form(
    request: Request,
    lead_id: int,
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    template_names = site_generator.available_templates()
    if not template_names:
        raise HTTPException(
            status_code=500,
            detail="لا توجد قوالب في مجلد site_templates/ — أضف قالب .html واحداً على الأقل.",
        )

    prefill = site_generator.build_prefill(lead, _latest_pain_report(lead))
    return templates.TemplateResponse(
        request=request,
        name="sites/generate.html",
        context={
            "lead": lead,
            "templates_list": template_names,
            "form": {
                **prefill,
                "services": site_generator.services_to_text(prefill["services"]),
                "testimonials": site_generator.testimonials_to_text(prefill["testimonials"]),
                "images": "\n".join(prefill["images"]),
                "template_name": template_names[0],
            },
            "preview_html": None,
            "has_pain_report": bool(lead.pain_reports),
        },
    )


@router.post("/leads/{lead_id}/generate", response_class=HTMLResponse)
def generate_action(
    request: Request,
    lead_id: int,
    action: str = Form(...),  # preview أو save
    template_name: str = Form(...),
    name: str = Form(...),
    district_city: str = Form(""),
    phone: str = Form(""),
    headline: str = Form(""),
    subline: str = Form(""),
    about: str = Form(""),
    services: str = Form(""),
    testimonials: str = Form(""),
    images: str = Form(""),
    accent_color: str = Form(site_generator.DEFAULT_ACCENT),
    session: Session = Depends(get_session),
):
    lead = _get_lead_or_404(session, lead_id)
    template_names = site_generator.available_templates()
    if template_name not in template_names:
        raise HTTPException(status_code=400, detail="قالب غير معروف")

    context = _form_to_context(
        name, district_city, phone, headline, subline, about,
        services, testimonials, images, accent_color,
    )
    html = site_generator.render_site(template_name, context)

    if action == "save":
        path = site_generator.save_site(lead.id, html)
        site = GeneratedSite(
            lead_id=lead.id,
            template_name=template_name,
            file_path=str(path),
            status=SiteStatus.draft,
        )
        session.add(site)
        session.add(Interaction(
            lead_id=lead.id,
            type=InteractionType.note,
            direction=InteractionDirection.out,
            content=f"توليد موقع عينة بقالب «{template_name}» — بانتظار المراجعة البشرية.",
        ))
        lead.updated_at = datetime.now(timezone.utc)
        session.add(lead)
        session.commit()
        msg = quote("حُفظ الموقع كمسودة. لا يُعتمد ولا يُنشر إلا بعد مراجعتك البشرية أدناه.")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)

    # action == "preview": إعادة عرض النموذج بنفس المدخلات مع المعاينة في iframe
    return templates.TemplateResponse(
        request=request,
        name="sites/generate.html",
        context={
            "lead": lead,
            "templates_list": template_names,
            "form": {
                **context,
                "services": services,
                "testimonials": testimonials,
                "images": images,
                "template_name": template_name,
            },
            "preview_html": html,
            "has_pain_report": bool(lead.pain_reports),
        },
    )


# ---------- بوابة المراجعة البشرية ----------

@router.get("/sites", response_class=HTMLResponse)
def list_sites(
    request: Request,
    msg: str = "",
    deploy_log: str = "",
    session: Session = Depends(get_session),
):
    sites = session.exec(
        select(GeneratedSite).order_by(GeneratedSite.created_at.desc())
    ).all()
    return templates.TemplateResponse(
        request=request,
        name="sites/list.html",
        context={
            "sites": sites,
            "msg": msg,
            "deploy_log": deploy_log,
            "netlify_installed": site_generator.netlify_cli_path() is not None,
        },
    )


@router.get("/sites/{site_id}/view", response_class=HTMLResponse)
def view_site(site_id: int, session: Session = Depends(get_session)):
    """عرض ملف الموقع المحفوظ كما هو (للمعاينة في iframe أو تبويب مستقل)."""
    site = _get_site_or_404(session, site_id)
    path = Path(site.file_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="ملف الموقع غير موجود على القرص")
    return FileResponse(path, media_type="text/html")


@router.post("/sites/{site_id}/approve")
def approve_site(
    site_id: int,
    confirm_reviewed: str = Form(""),
    session: Session = Depends(get_session),
):
    """الاعتماد لا يتم إلا بإقرار بشري صريح بمراجعة المحتوى."""
    site = _get_site_or_404(session, site_id)
    if confirm_reviewed != "1":
        msg = quote("رُفض الاعتماد: يجب تأكيد خانة «تحققت أن كل المعلومات صحيحة ولا يوجد محتوى مخترع».")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)
    if site.status != SiteStatus.draft:
        msg = quote("هذا الموقع معتمد أو منشور بالفعل.")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)

    site.status = SiteStatus.approved
    session.add(site)
    session.add(Interaction(
        lead_id=site.lead_id,
        type=InteractionType.note,
        direction=InteractionDirection.out,
        content="اعتماد موقع العينة بعد مراجعة بشرية للمحتوى.",
    ))
    session.commit()
    msg = quote("اعتُمد الموقع — يمكنك الآن نشره.")
    return RedirectResponse(f"/sites?msg={msg}", status_code=303)


# ---------- النشر ----------

@router.post("/sites/{site_id}/publish")
def publish_site(site_id: int, session: Session = Depends(get_session)):
    site = _get_site_or_404(session, site_id)
    if site.status == SiteStatus.draft:
        msg = quote("لا يمكن النشر قبل الاعتماد: راجع المحتوى واعتمده أولاً.")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)
    if not Path(site.file_path).is_file():
        msg = quote("ملف الموقع غير موجود على القرص — أعد التوليد والحفظ.")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)

    lead = _get_lead_or_404(session, site.lead_id)
    if site_generator.netlify_cli_path() is None:
        msg = quote("Netlify CLI غير مثبت — استخدم الرفع اليدوي على netlify.com/drop (التعليمات بالأسفل).")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)

    url, log = site_generator.deploy_to_netlify(site, lead)
    if url is None:
        msg = quote("فشل النشر عبر Netlify CLI — راجع السجل أدناه أو استخدم الرفع اليدوي.")
        return RedirectResponse(f"/sites?msg={msg}&deploy_log={quote(log[:3000])}", status_code=303)

    site.live_url = url
    site.status = SiteStatus.published
    session.add(site)
    session.add(Interaction(
        lead_id=lead.id,
        type=InteractionType.note,
        direction=InteractionDirection.out,
        content=f"نُشر موقع العينة على Netlify: {url}",
    ))
    lead.updated_at = datetime.now(timezone.utc)
    session.add(lead)
    session.commit()
    msg = quote(f"نُشر الموقع بنجاح: {url}")
    return RedirectResponse(f"/sites?msg={msg}", status_code=303)


@router.post("/sites/{site_id}/mark-published")
def mark_published(
    site_id: int,
    live_url: str = Form(...),
    session: Session = Depends(get_session),
):
    """بعد الرفع اليدوي على netlify.com/drop: تسجيل الرابط يدوياً."""
    site = _get_site_or_404(session, site_id)
    if site.status == SiteStatus.draft:
        msg = quote("لا يمكن النشر قبل الاعتماد: راجع المحتوى واعتمده أولاً.")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)
    url = live_url.strip()
    if not url.startswith(("http://", "https://")):
        msg = quote("الرابط غير صالح — يجب أن يبدأ بـ https://")
        return RedirectResponse(f"/sites?msg={msg}", status_code=303)

    site.live_url = url
    site.status = SiteStatus.published
    session.add(site)
    session.add(Interaction(
        lead_id=site.lead_id,
        type=InteractionType.note,
        direction=InteractionDirection.out,
        content=f"نُشر موقع العينة (رفع يدوي): {url}",
    ))
    session.commit()
    msg = quote("سُجّل الرابط وتحوّلت الحالة إلى «منشور».")
    return RedirectResponse(f"/sites?msg={msg}", status_code=303)


@router.get("/sites/{site_id}/download")
def download_site(site_id: int, session: Session = Depends(get_session)):
    """تنزيل مجلد الموقع كملف zip جاهز للسحب والإفلات على netlify.com/drop."""
    site = _get_site_or_404(session, site_id)
    site_dir = Path(site.file_path).parent
    if not site_dir.is_dir():
        raise HTTPException(status_code=404, detail="مجلد الموقع غير موجود")
    payload = site_generator.zip_site(site_dir)
    return Response(
        content=payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="site-lead-{site.lead_id}.zip"'},
    )
