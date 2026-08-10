"""الصفحة الرئيسية (مؤقتة)."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlmodel import Session, func, select

from app import config
from app.database import get_session
from app.models import Lead
from app.templating import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def home(request: Request, session: Session = Depends(get_session)):
    leads_count = session.exec(select(func.count()).select_from(Lead)).one()
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "leads_count": leads_count,
            "telegram_enabled": config.telegram_enabled(),
            "google_places_enabled": config.google_places_enabled(),
        },
    )
