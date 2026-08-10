"""نقطة تشغيل تطبيق طيف CRM."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import config
from app.database import init_db
from app.routers import home, leads, sites


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="طيف CRM", lifespan=lifespan)

app.mount("/static", StaticFiles(directory=str(config.BASE_DIR / "app" / "static")), name="static")

app.include_router(home.router)
app.include_router(leads.router)
app.include_router(sites.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
