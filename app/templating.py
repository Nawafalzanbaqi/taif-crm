"""كائن القوالب المشترك مع الترجمات العربية المستخدمة في الواجهة."""
from fastapi.templating import Jinja2Templates

from app import config
from app.services.scoring import GENERATION_THRESHOLD, temperature

STAGE_LABELS = {
    "new": "جديد",
    "qualified": "مؤهَّل",
    "site_built": "الموقع جاهز",
    "contacted": "تم التواصل",
    "replied": "ردّ علينا",
    "negotiating": "تفاوض",
    "won": "صفقة ناجحة",
    "lost": "مستبعد",
}

WEBSITE_LABELS = {
    "none": "بدون موقع",
    "basic": "موقع بدائي",
    "real": "موقع حقيقي",
}

INTERACTION_TYPE_LABELS = {
    "whatsapp": "واتساب",
    "call": "مكالمة",
    "meeting": "اجتماع",
    "note": "ملاحظة",
}

DIRECTION_LABELS = {
    "out": "صادر",
    "in": "وارد",
}

SITE_STATUS_LABELS = {
    "draft": "مسودة",
    "approved": "معتمد",
    "published": "منشور",
}

templates = Jinja2Templates(directory=str(config.BASE_DIR / "app" / "templates"))
templates.env.globals.update(
    stage_labels=STAGE_LABELS,
    website_labels=WEBSITE_LABELS,
    interaction_type_labels=INTERACTION_TYPE_LABELS,
    direction_labels=DIRECTION_LABELS,
    site_status_labels=SITE_STATUS_LABELS,
    temperature=temperature,
    generation_threshold=GENERATION_THRESHOLD,
)
