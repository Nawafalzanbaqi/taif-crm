"""إعدادات التطبيق — تُقرأ من ملف .env إن وُجد.

كل المفاتيح اختيارية: النظام يعمل بدونها، وتُفعَّل الميزات المرتبطة بها
(إشعارات تيليجرام، البحث في Google Places) فقط عند توفرها.
"""
from pathlib import Path

from dotenv import load_dotenv
import os

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

# تيليجرام (اختياري) — لإرسال إشعارات المتابعة
TELEGRAM_BOT_TOKEN: str | None = os.getenv("TELEGRAM_BOT_TOKEN") or None
TELEGRAM_CHAT_ID: str | None = os.getenv("TELEGRAM_CHAT_ID") or None

# Google Places (اختياري) — لجلب بيانات العملاء المحتملين من الخرائط
GOOGLE_PLACES_API_KEY: str | None = os.getenv("GOOGLE_PLACES_API_KEY") or None

# المسارات الأساسية
DATA_DIR = BASE_DIR / "data"
GENERATED_SITES_DIR = BASE_DIR / "generated_sites"
SITE_TEMPLATES_DIR = BASE_DIR / "site_templates"

DATABASE_URL = f"sqlite:///{DATA_DIR / 'taif_crm.db'}"


def telegram_enabled() -> bool:
    return bool(TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)


def google_places_enabled() -> bool:
    return bool(GOOGLE_PLACES_API_KEY)
