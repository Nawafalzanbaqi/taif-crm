"""تهيئة قاعدة البيانات (SQLite عبر SQLModel)."""
from sqlmodel import Session, SQLModel, create_engine

from app import config

config.DATA_DIR.mkdir(parents=True, exist_ok=True)
config.GENERATED_SITES_DIR.mkdir(parents=True, exist_ok=True)
config.SITE_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    config.DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)


def init_db() -> None:
    """إنشاء الجداول إن لم تكن موجودة، وإضافة الأعمدة الجديدة لقواعد بيانات قائمة."""
    # الاستيراد هنا يضمن تسجيل كل النماذج قبل إنشاء الجداول
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    _migrate_lead_columns()


def _migrate_lead_columns() -> None:
    """ترحيل خفيف: SQLite لا يضيف أعمدة جديدة عبر create_all."""
    new_columns = {"reviews_text": "TEXT", "competitors": "TEXT"}
    with engine.connect() as conn:
        existing = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(lead)")}
        for name, sql_type in new_columns.items():
            if name not in existing:
                conn.exec_driver_sql(f"ALTER TABLE lead ADD COLUMN {name} {sql_type}")
        conn.commit()


def get_session():
    """Dependency لجلسات قاعدة البيانات في FastAPI."""
    with Session(engine) as session:
        yield session
