"""مولّد مواقع العينات: تعبئة مسبقة ذكية، عرض قوالب Jinja2، حفظ، ونشر على Netlify.

مبدأ أساسي: التعبئة المسبقة «اقتراحات» فقط — الشهادات تُقتبس حرفياً من نص
مراجعات العميل الحقيقية (لا تُؤلَّف)، وكل المحتوى يمر ببوابة مراجعة بشرية
قبل الاعتماد أو النشر.
"""
import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app import config
from app.models import GeneratedSite, Lead, PainReport
from app.services.pain_analyzer import PRAISE_LEXICON, _split_sentences, normalize

DEFAULT_ACCENT = "#c9a35f"  # ذهبي فاخر

_env = Environment(
    loader=FileSystemLoader(str(config.SITE_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


# ---------- القوالب المتاحة ----------

def available_templates() -> list[str]:
    """أسماء القوالب (بدون الامتداد) الموجودة في site_templates/."""
    return sorted(p.stem for p in config.SITE_TEMPLATES_DIR.glob("*.html"))


# ---------- التعبئة المسبقة من بيانات العميل وتقرير الألم ----------

# خدمات افتراضية بحسب كلمات مفتاحية في القطاع — مجرد اقتراحات قابلة للتعديل
SECTOR_SERVICES: list[tuple[list[str], list[dict]]] = [
    (["ديكور", "تشطيب", "تصميم داخلي"], [
        {"title": "تصميم داخلي متكامل", "description": "من المخطط إلى آخر لمسة — تصاميم تعكس ذوقك وتناسب مساحتك."},
        {"title": "أسقف وجبس بورد", "description": "تنفيذ أسقف مستعارة وديكورات جبسية بدقة وخامات عالية."},
        {"title": "دهانات وتشطيبات", "description": "دهانات حديثة وتشطيبات نهائية بعناية فائقة بالتفاصيل."},
        {"title": "تنفيذ كامل تسليم مفتاح", "description": "نتولى المشروع كاملاً وتستلمه جاهزاً في الموعد المتفق عليه."},
    ]),
    (["مقاولات", "بناء", "ترميم"], [
        {"title": "بناء وتشييد", "description": "تنفيذ هيكل إنشائي بإشراف هندسي والتزام بالمواصفات."},
        {"title": "ترميم وتجديد", "description": "إعادة الحياة للمباني القائمة بحلول عملية واقتصادية."},
        {"title": "تشطيبات داخلية وخارجية", "description": "تشطيب كامل بخامات مضمونة وجودة تنفيذ عالية."},
        {"title": "إشراف وإدارة مشاريع", "description": "متابعة دقيقة للجدول الزمني والتكاليف حتى التسليم."},
    ]),
    (["عياد", "طب", "أسنان"], [
        {"title": "استشارات وتشخيص", "description": "تقييم شامل لحالتك ووضع خطة علاجية واضحة."},
        {"title": "علاج متخصص", "description": "أحدث الأجهزة والبروتوكولات العلاجية المعتمدة."},
        {"title": "متابعة دورية", "description": "نتابع حالتك بعد العلاج لضمان أفضل النتائج."},
    ]),
]

GENERIC_SERVICES = [
    {"title": "جودة بلا مساومة", "description": "خامات مختارة بعناية وتنفيذ يطابق المواصفات المتفق عليها."},
    {"title": "التزام بالمواعيد", "description": "جدول زمني واضح من اليوم الأول، وتسليم في الوقت المحدد."},
    {"title": "أسعار شفافة", "description": "عرض سعر مفصّل وواضح — لا مفاجآت ولا تكاليف خفية."},
]


def _district_city(lead: Lead) -> str:
    parts = [p for p in (lead.district, lead.city) if p]
    return "، ".join(parts) if parts else "المملكة العربية السعودية"


def _suggest_services(sector: str | None) -> list[dict]:
    norm_sector = normalize(sector or "")
    for keywords, services in SECTOR_SERVICES:
        if any(normalize(kw) in norm_sector for kw in keywords):
            return services
    return GENERIC_SERVICES


def suggest_testimonials(reviews_text: str, limit: int = 4) -> list[dict]:
    """اقتراح شهادات من جُمل المدح الحقيقية في مراجعات العميل — اقتباس لا تأليف."""
    all_stems = [stem for stems in PRAISE_LEXICON.values() for stem in stems]
    suggestions: list[dict] = []
    for sentence in _split_sentences(reviews_text):
        if len(sentence) < 15 or len(sentence) > 220:
            continue
        norm_sentence = normalize(sentence)
        if any(re.search(stem, norm_sentence) for stem in all_stems):
            suggestions.append({"text": sentence, "author": ""})
            if len(suggestions) >= limit:
                break
    return suggestions


def _suggest_headline(lead: Lead, strengths: list[dict]) -> str:
    sector = lead.sector or "خدمات"
    if strengths:
        return f"{strengths[0]['label']} التي يشهد بها عملاء"
    return f"{sector} بمعايير تليق بك من"


def _suggest_subline(lead: Lead, strengths: list[dict]) -> str:
    parts: list[str] = []
    if lead.rating is not None:
        rating_part = f"تقييم {lead.rating:.1f} ⭐ على خرائط جوجل"
        if lead.reviews_count:
            rating_part += f" من {lead.reviews_count} مراجعة"
        parts.append(rating_part)
    if strengths:
        top = " و".join(s["label"] for s in strengths[:2])
        parts.append(f"عملاؤنا يشيدون بـ{top}")
    if not parts:
        parts.append(f"خبرة موثوقة في {_district_city(lead)}")
    return " — ".join(parts) + "."


def _suggest_about(lead: Lead, strengths: list[dict]) -> str:
    sector = lead.sector or "نشاطنا"
    where = _district_city(lead)
    text = f"في {lead.name}، نمارس {sector} في {where} بشغف حرفيّ حقيقي."
    if lead.rating is not None:
        text += f" تقييمنا {lead.rating:.1f} على خرائط جوجل لم يأتِ من فراغ —"
    else:
        text += " سمعتنا بين عملائنا لم تأتِ من فراغ —"
    if strengths:
        top = "، و".join(s["label"] for s in strengths[:3])
        text += f" بل من مراجعات تتكرر فيها كلمات مثل: {top}."
    else:
        text += " بل من أعمال نعتز بكل تفصيلة فيها."
    text += " كل مشروع نتعامل معه كأنه مشروعنا الخاص: نسمع، نخطط، ننفذ، ونسلّم بضمير."
    return text


def build_prefill(lead: Lead, pain_report: PainReport | None) -> dict:
    """أفضل التخمينات لتعبئة نموذج التوليد — كلها قابلة للتعديل قبل الاعتماد."""
    strengths = pain_report.strengths if pain_report else []
    return {
        "name": lead.name,
        "district_city": _district_city(lead),
        "phone": lead.phone or "",
        "headline": _suggest_headline(lead, strengths),
        "subline": _suggest_subline(lead, strengths),
        "about": _suggest_about(lead, strengths),
        "services": _suggest_services(lead.sector),
        "testimonials": suggest_testimonials(lead.reviews_text or ""),
        "images": [],
        "accent_color": DEFAULT_ACCENT,
    }


# ---------- تحويل حقول النموذج النصية إلى بُنى القالب ----------

def parse_services(raw: str) -> list[dict]:
    """سطر لكل خدمة بصيغة: «العنوان | الوصف»."""
    services = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        title, _, description = line.partition("|")
        services.append({"title": title.strip(), "description": description.strip()})
    return services


def parse_testimonials(raw: str) -> list[dict]:
    """سطر لكل شهادة بصيغة: «النص | اسم صاحبها (اختياري)»."""
    testimonials = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        text, _, author = line.partition("|")
        testimonials.append({"text": text.strip(), "author": author.strip()})
    return testimonials


def parse_images(raw: str) -> list[str]:
    """سطر لكل رابط صورة."""
    return [line.strip() for line in raw.splitlines() if line.strip()]


def services_to_text(services: list[dict]) -> str:
    return "\n".join(f"{s['title']} | {s['description']}" for s in services)


def testimonials_to_text(testimonials: list[dict]) -> str:
    return "\n".join(
        f"{t['text']} | {t.get('author', '')}".rstrip(" |") for t in testimonials
    )


# ---------- العرض والحفظ ----------

def render_site(template_name: str, context: dict) -> str:
    """عرض قالب الموقع بمحتوى النموذج — يعيد HTML كاملاً."""
    template = _env.get_template(f"{template_name}.html")
    return template.render(**context)


def save_site(lead_id: int, html: str) -> Path:
    """كتابة index.html في generated_sites/{lead_id}/ وإعادة المسار."""
    site_dir = config.GENERATED_SITES_DIR / str(lead_id)
    site_dir.mkdir(parents=True, exist_ok=True)
    path = site_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    return path


def zip_site(site_dir: Path) -> bytes:
    """ضغط مجلد الموقع لرفعه يدوياً على netlify.com/drop."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for file in site_dir.rglob("*"):
            if file.is_file():
                zf.write(file, file.relative_to(site_dir))
    return buffer.getvalue()


# ---------- النشر على Netlify ----------

def netlify_cli_path() -> str | None:
    """مسار Netlify CLI إن كان مثبتاً، وإلا None."""
    return shutil.which("netlify")


def _extract_deploy_url(output: str) -> str | None:
    """استخراج رابط النشر من مخرجات CLI (يفضَّل JSON ثم البحث النصي)."""
    for line in output.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            for key in ("ssl_url", "url", "deploy_ssl_url", "deploy_url"):
                if data.get(key):
                    return data[key]
    match = re.search(r"https://[\w.-]+\.netlify\.app[^\s\"']*", output)
    return match.group(0) if match else None


def deploy_to_netlify(site: GeneratedSite, lead: Lead) -> tuple[str | None, str]:
    """تشغيل netlify deploy على مجلد الموقع.

    يعيد (الرابط أو None، سجل المخرجات للعرض عند الفشل).
    يربط المجلد بموقع Netlify جديد عند أول نشر (--site عبر إنشاء تلقائي إن لزم).
    """
    cli = netlify_cli_path()
    if cli is None:
        return None, "Netlify CLI غير مثبت."

    site_dir = Path(site.file_path).parent
    site_name = f"taif-lead-{lead.id}"
    attempts = [
        # المحاولة الأولى: مجلد مرتبط مسبقاً (أو متغير NETLIFY_SITE_ID)
        [cli, "deploy", "--prod", "--dir", str(site_dir), "--json"],
        # الثانية: إنشاء موقع جديد باسم مشتق من العميل (مدعومة في إصدارات CLI الحديثة)
        [cli, "deploy", "--prod", "--dir", str(site_dir), "--json", "--create-site", site_name],
    ]

    logs: list[str] = []
    for cmd in attempts:
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=180,
                cwd=str(site_dir),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            logs.append(f"$ {' '.join(cmd)}\n{exc}")
            continue
        output = (result.stdout or "") + "\n" + (result.stderr or "")
        logs.append(f"$ {' '.join(cmd)}\n{output.strip()}")
        url = _extract_deploy_url(output)
        if result.returncode == 0 and url:
            return url, "\n\n".join(logs)
    return None, "\n\n".join(logs)
