"""حساب درجة أولوية العميل المحتمل (0-100) ووسم الحرارة.

الفكرة: أفضل عميل هو نشاط ناجح وموثوق (تقييم ومراجعات عالية)
لكن حضوره الرقمي ضعيف (لا موقع أو موقع بدائي) ولديه مواد جيدة
(صور عالية الجودة) تسهّل بناء موقع مميز له.
"""
from app.models import Lead, WebsiteStatus

# الحد الأدنى لإظهار زر «توليد موقع» بدون تجاوز يدوي
GENERATION_THRESHOLD = 70


def compute_score(lead: Lead) -> int:
    score = 0

    # تقييم جوجل (حتى 25 نقطة)
    if lead.rating is not None:
        if lead.rating >= 4.5:
            score += 25
        elif lead.rating >= 4.0:
            score += 15
        else:
            score += 5

    # عدد المراجعات (حتى 15 نقطة)
    reviews = lead.reviews_count or 0
    if reviews >= 20:
        score += 15
    elif reviews >= 10:
        score += 10
    elif reviews >= 5:
        score += 5

    # حالة الموقع: من لا يملك موقعاً هو الفرصة الأكبر، وصاحب الموقع الحقيقي مستبعد
    if lead.has_website == WebsiteStatus.none:
        score += 25
    elif lead.has_website == WebsiteStatus.basic:
        score += 20

    # جودة الصور المتاحة 0-3 (حتى 24 نقطة)
    score += max(0, min(lead.photos_quality, 3)) * 8

    # معروف اسم صاحب القرار
    if lead.decision_maker_name:
        score += 6

    return min(score, 100)


def temperature(score: int) -> dict:
    """وسم حرارة العميل بحسب الدرجة — يُستخدم في القوالب."""
    if score >= GENERATION_THRESHOLD:
        return {"label": "ساخن 🔥", "css": "hot"}
    if score >= 50:
        return {"label": "دافئ", "css": "warm"}
    return {"label": "بارد", "css": "cold"}
