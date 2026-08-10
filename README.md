# Taif CRM — طيف

A lightweight, Arabic-first (RTL) CRM for web-design freelancers and agencies: track leads from map discovery to closed deal, score them automatically, and generate pitch-ready demo websites for each prospect.

> 🇸🇦 التوثيق العربي متوفر في [README.ar.md](README.ar.md)

## Features

- **Lead pipeline** — capture businesses (sector, district, rating, current web presence) and move them through a sales funnel (`new → contacted → meeting → won/lost`)
- **Automatic priority scoring (0–100)** — a thriving business (high rating, many reviews) with a weak digital presence (no/basic website) is a golden opportunity
- **Pain reports** — structured analysis of each lead's digital gaps, competitor comparison, and the selling angle
- **Demo site generator** — pre-filled from lead data, rendered from Jinja2 templates, with a mandatory human-review gate before anything is approved or published (Netlify CLI integration)
- **Interactions & follow-ups** — log WhatsApp/calls/meetings, schedule reminders, optional Telegram notifications
- **Message templates** — reusable outreach texts with `{name}`, `{link}`, `{rating}` variables

## Tech Stack

| Layer     | Technology                          |
|-----------|-------------------------------------|
| Backend   | Python 3.11+, FastAPI, SQLModel     |
| Database  | SQLite (auto-created on first run)  |
| Frontend  | Server-rendered Jinja2, RTL Arabic  |
| Deploy    | Netlify CLI (optional, for demo sites) |

## Getting Started

```powershell
# 1) Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1        # Windows
# source .venv/bin/activate       # macOS/Linux

# 2) Install dependencies
pip install -r requirements.txt

# 3) (Optional) configure API keys — the app runs fine without them
copy .env.example .env
```

Run the app:

```powershell
python -m app.main
# or: uvicorn app.main:app --port 8000 --reload
```

Open <http://localhost:8000>. The database is created automatically at `data/taif_crm.db`.

Seed one **fictional** demo lead (safe to run repeatedly):

```powershell
python seed.py
```

## Configuration (all optional)

| Key                     | Purpose                                        |
|-------------------------|------------------------------------------------|
| `TELEGRAM_BOT_TOKEN`    | Send follow-up reminders via Telegram          |
| `TELEGRAM_CHAT_ID`      | Chat that receives the notifications           |
| `GOOGLE_PLACES_API_KEY` | Pull business data from Google Maps            |

Missing keys simply disable the related feature — everything else keeps working.

## Project Structure

```
taif-crm/
├── app/
│   ├── main.py          # App entry point
│   ├── config.py        # Settings (read from .env)
│   ├── models.py        # SQLModel database models
│   ├── database.py      # SQLite initialization
│   ├── routers/         # Web routes
│   ├── services/        # Business logic (e.g. lead scoring)
│   ├── templates/       # Jinja2 templates (Arabic RTL)
│   └── static/          # CSS and assets
├── data/                # SQLite database (gitignored)
├── generated_sites/     # Generated demo sites (per lead)
├── site_templates/      # Demo-site Jinja2 templates
├── seed.py              # Fictional demo data
└── requirements.txt
```

## Demo Site Lifecycle

**Generate → Preview → Save (draft) → Human review → Approve → Publish**

Testimonials are quoted verbatim from the lead's real reviews — never invented — and nothing can be published before a human confirms the content is accurate. Add a new `.html` Jinja2 file to `site_templates/` and it appears in the template picker automatically.

## License

MIT
