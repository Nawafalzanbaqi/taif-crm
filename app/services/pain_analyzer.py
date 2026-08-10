"""تحليل ألم العميل محلياً: قواعد ومعالجة نصية عربية بدون أي API خارجي.

المدخلات: نص المراجعات المنسوخ يدوياً من خرائط جوجل + بيانات العميل
(التقييم، حالة الموقع، القطاع، الحي، المنافسون).
المخرجات: قاموس بحقول PainReport جاهزة للحفظ.
"""
import re

from app.models import Lead, WebsiteStatus

# ---------- تطبيع النص العربي ----------

# الحركات وعلامة التطويل
_TASHKEEL = re.compile(r"[ؐ-ًؚ-ْٰـ]")

_LETTER_MAP = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا",
    "ى": "ي", "ئ": "ي", "ؤ": "و",
})


def normalize(text: str) -> str:
    """إزالة الحركات وتوحيد أشكال الحروف لتسهيل المطابقة."""
    return _TASHKEEL.sub("", text).translate(_LETTER_MAP)


def _split_sentences(text: str) -> list[str]:
    """تقسيم نص المراجعات إلى جمل قصيرة قابلة للاقتباس."""
    parts = re.split(r"[.!؟?\n…]+", text)
    return [p.strip(" \t،,-—") for p in parts if len(p.strip()) >= 4]


# ---------- معجم المدح والشكاوى ----------
# لكل سمة: قائمة جذور مطبَّعة تُطابَق كمقاطع داخل النص.

PRAISE_LEXICON: dict[str, list[str]] = {
    "الدقة": ["دقه", "دقيق", "بالملي", "مضبوط"],
    "الأمانة والمصداقية": ["امانه", "امين", "صادق", "مصداقي", "ثقه"],
    "الالتزام بالمواعيد": ["التزام", "ملتزم", "بالموعد", "بالوقت المحدد", "في الوقت"],
    "السرعة": ["سرعه", "سريع", "انجاز"],
    "النظافة والترتيب": ["نظافه", "نظيف", "مرتب", "ترتيب"],
    "الأسعار المناسبة": ["سعر مناسب", "اسعار مناسب", "سعر ممتاز", "اسعار ممتاز", "ارخص", "سعر معقول", "اسعار معقول"],
    "الجودة": ["جوده", "خامات ممتاز", "شغل نظيف", "شغل ممتاز"],
    "حسن التعامل": ["تعامل", "اخلاق", "ذوق", "محترم", "راقي", "تعاون"],
    "الإتقان والاحتراف": ["اتقان", "متقن", "محترف", "احتراف", "خبره", "فنان", "ابداع", "مبدع"],
    "التميز العام": ["ممتاز", "رايع", "رائع", "مميز", "يستاهل", "افضل", r"(?<!ما )(?<!لا )انصح"],
}

COMPLAINT_LEXICON: dict[str, list[str]] = {
    "التأخير": ["تاخير", "تاخر", "متاخر", "تطويل", "بطيء", "بطء"],
    "المماطلة": ["مماطل", "وعود", "يسوف", "تسويف"],
    "السعر المرتفع": ["غالي", "مبالغ", "غلاء", "اسعار مرتفعه"],
    "تجربة سيئة": ["سيء", "سييه", "سيئه", "للاسف", "محبط", "خيبه", "ندمت", "زفت"],
    "التحذير من التعامل": ["ما انصح", "لا انصح", "لا تتعاملو", "ما اكرر", "احذر", "نصب", "احتيال"],
    "ضعف التواصل": ["ما يرد", "لا يرد", "ما رد", "تجاهل", "صعوبه التواصل"],
}


def extract_strengths(reviews_text: str) -> list[dict]:
    """عدّ كلمات المدح المتكررة، مرتبة من الأقوى."""
    norm = normalize(reviews_text)
    found = []
    for label, stems in PRAISE_LEXICON.items():
        count = sum(len(re.findall(stem, norm)) for stem in stems)
        if count:
            found.append({"label": label, "count": count})
    found.sort(key=lambda s: s["count"], reverse=True)
    return found


def extract_complaints(reviews_text: str) -> list[dict]:
    """استخراج الشكاوى مع الجمل الأصلية التي وردت فيها (حتى 3 اقتباسات لكل شكوى)."""
    sentences = _split_sentences(reviews_text)
    found = []
    for label, stems in COMPLAINT_LEXICON.items():
        count = 0
        quotes: list[str] = []
        for sentence in sentences:
            norm_sentence = normalize(sentence)
            hits = sum(len(re.findall(stem, norm_sentence)) for stem in stems)
            if hits:
                count += hits
                if len(quotes) < 3:
                    quotes.append(sentence[:160])
        if count:
            found.append({"label": label, "count": count, "quotes": quotes})
    found.sort(key=lambda c: c["count"], reverse=True)
    return found


# ---------- تشخيص الوضع الرقمي ----------

DIGITAL_LOSS = {
    WebsiteStatus.none: "العملاء الذين يبحثون في جوجل لا يجدونك فيذهبون للمنافسين.",
    WebsiteStatus.basic: "صفحتك المجانية تعطي انطباعاً لا يليق بتقييمك.",
    WebsiteStatus.real: "موقعك موجود، لكن السؤال: هل يعكس مستوى الإشادة في مراجعاتك؟",
}

DIGITAL_STATUS_DESC = {
    WebsiteStatus.none: "لا يملك أي موقع إلكتروني — حضوره الرقمي يقتصر على خرائط جوجل.",
    WebsiteStatus.basic: "يملك صفحة مجانية بدائية فقط، لا موقعاً حقيقياً يعرض أعماله.",
    WebsiteStatus.real: "يملك موقعاً حقيقياً متكاملاً (فرصة محدودة — مستبعد من التأهيل).",
}


def _rating_phrase(lead: Lead) -> str:
    if lead.rating is None:
        return "نشاطك"
    return f"تقييمك {lead.rating:.1f}"


def build_competitor_gap(lead: Lead) -> str | None:
    """صياغة فجوة المنافسين من الأسماء المُدخلة يدوياً."""
    names = [n.strip() for n in re.split(r"[،,\n]+", lead.competitors or "") if n.strip()]
    if not names:
        return None
    if lead.district:
        district = lead.district.strip()
        where = f"في {district}" if district.startswith("حي") else f"في حي {district}"
    else:
        where = "في منطقتك"
    listed = "، و".join(names) if len(names) <= 2 else "، ".join(names[:-1]) + "، و" + names[-1]
    return (
        f"{where} وحده، {listed} يملكون مواقع إلكترونية تظهر لمن يبحث في جوجل — "
        f"بينما صاحب التقييم الأعلى يقف خارج نتائج البحث. كل يوم تأخير هو عميل يذهب إليهم."
    )


def build_pain_summary(
    lead: Lead,
    strengths: list[dict],
    complaints: list[dict],
    competitor_gap: str | None,
) -> str:
    """فقرة عربية تلخّص ألم العميل الأساسي."""
    sector = lead.sector or "نشاط"
    parts: list[str] = []

    if lead.rating is not None and strengths:
        top = "، و".join(s["label"] for s in strengths[:3])
        parts.append(
            f"{sector} يحمل تقييم {lead.rating:.1f} ومراجعات تشيد بـ{top} — "
            f"سمعة كهذه تُبنى في سنوات."
        )
    elif lead.rating is not None:
        parts.append(f"{sector} يحمل تقييم {lead.rating:.1f} على خرائط جوجل.")
    elif strengths:
        top = "، و".join(s["label"] for s in strengths[:3])
        parts.append(f"مراجعات العملاء تشيد بـ{top}.")
    else:
        parts.append(f"{sector} له حضور على خرائط جوجل.")

    parts.append(f"المشكلة: {DIGITAL_LOSS[lead.has_website]}")
    parts.append(
        "السمعة موجودة لكنها حبيسة الخرائط؛ من يصل إليه عبر توصية ويبحث عن دليل إضافي لا يجد شيئاً يحسم قراره."
    )

    if complaints:
        worst = complaints[0]["label"]
        parts.append(
            f"كما تتكرر في المراجعات شكوى «{worst}» — موقع يوضح آلية العمل والتواصل يخفف أثرها بدل أن تتضخم بلا ردّ."
        )

    if competitor_gap:
        parts.append(competitor_gap)

    return " ".join(parts)


def build_sales_angle(lead: Lead, strengths: list[dict]) -> str:
    """جملة أو جملتان تُستخدمان حرفياً في رسالة التواصل:
    تربطان أقوى نقطة قوة بأكبر خسارة رقمية."""
    rating = _rating_phrase(lead)
    strength = strengths[0]["label"] if strengths else "جودة خدمتك"

    if lead.has_website == WebsiteStatus.none:
        return (
            f"{rating} ومراجعاتك تتغنى بـ«{strength}» — لكن من يبحث عنك في جوجل لا يجد ما يثبت ذلك. "
            f"موقع بسيط باسمك يحسم تردد العميل قبل أن يصل إلى منافسك."
        )
    if lead.has_website == WebsiteStatus.basic:
        return (
            f"{rating} يضعك في الصدارة، لكن صفحتك المجانية تعطي انطباعاً لا يليق به. "
            f"موقع يعرض «{strength}» التي يشيد بها عملاؤك يحوّل الباحثين إلى اتصالات."
        )
    return (
        f"{rating} ومراجعاتك تشيد بـ«{strength}» — "
        f"والسؤال: هل موقعك الحالي يعرض ذلك بالمستوى نفسه؟"
    )


def analyze_pain(lead: Lead) -> dict:
    """التحليل الكامل — يعيد قاموساً بحقول PainReport."""
    reviews_text = lead.reviews_text or ""
    strengths = extract_strengths(reviews_text)
    complaints = extract_complaints(reviews_text)
    competitor_gap = build_competitor_gap(lead)

    return {
        "digital_status": f"{DIGITAL_STATUS_DESC[lead.has_website]} {DIGITAL_LOSS[lead.has_website]}",
        "strengths": strengths,
        "complaints": complaints,
        "competitor_gap": competitor_gap,
        "pain_summary": build_pain_summary(lead, strengths, complaints, competitor_gap),
        "sales_angle": build_sales_angle(lead, strengths),
    }
