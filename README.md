# DropFix 🎙️

**Live demo:** https://dropfix-1.onrender.com/

> **Hackathon prototype — not a real service.** DropFix was built in a day for a hackathon. Everything is a demo: reports are stored locally for demonstration only, "Forwarded" is simulated, and nothing goes to any government or municipal authority.

Voice-first civic water-leak reporting system supporting **English, Tamil, and Hindi**.

Citizens speak or type a water complaint → AI extracts category, urgency, landmark → location via GPS/map → confirmation → submitted with a unique ID → community verification → admin dashboard with status tracking.

## Try the live demo

1. Open https://dropfix-1.onrender.com/ and report a leak by voice or text (English, Tamil, or Hindi).
2. Confirm it on the Verify page — 3 confirmations auto-verify a report.
3. Open the Admin page and log in as `admin_1` to see KPIs, charts, and status updates.

Note: the demo runs on Render's free tier, so the first load can take up to a minute while it wakes up.

## Architecture

```
Mic (Web Speech API, en-IN / ta-IN / hi-IN)
  → transcript + confidence
  → NLP service (LLM or keyword fallback → strict JSON)
  → missing-info loop ("landmark not found…")
  → location (GPS / tap-on-map)
  → TTS read-back confirmation
  → POST /complaints (duplicate merge within 100m)
  → SQLite DB → Map + Admin Dashboard → Status tracking
```

## Tech Stack

| Layer | Tech |
|-------|------|
| Frontend | React 19 + TypeScript + Tailwind CSS 4 + Vite |
| Backend | FastAPI + SQLite |
| Map | Leaflet + OpenStreetMap |
| Charts | Recharts |
| Voice | Web Speech API (SpeechRecognition + SpeechSynthesis) |
| NLP | LLM API (OpenAI/Gemini) + keyword demo fallback |

## Quick Start

### Prerequisites
- Python 3.12+
- Node.js 18+
- [uv](https://docs.astral.sh/uv/) (Python package manager)

### Backend
```bash
cd backend
cp ../.env.example ../.env   # edit LLM_API_KEY if you want live NLP
uv sync
uv run python seed.py       # seeds 20 Chennai complaints
uv run uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev                  # opens http://localhost:5173
```

### Tests
```bash
cd tests_e2e
uv run pytest
```

### Demo Mode
By default, `DEMO_MODE=true` — NLP extraction uses keyword rules (no API key needed). Responses are labeled **"Simulated (Demo Mode)"** in the UI.

To use a live LLM:
```
DEMO_MODE=false
LLM_PROVIDER=openai   # or "gemini"
LLM_API_KEY=sk-...
```

## Demo Credentials
No real auth — the app uses role switching:
- **Citizen**: default view, report + verify pages
- **Admin**: `admin_1` (click "Admin Login" on the Admin page)
- **Verifier user ID**: `citizen_demo_1` / `citizen_1` (auto-set in localStorage, switchable on Verify page)

## Pages

| Page | URL | Description |
|------|-----|-------------|
| Landing | `/` | Hero, feature cards, CTA |
| Report | `/report` | Voice/text → NLP → location → confirm → submit |
| Map | `/map` | Leaflet map with status-colored markers, filters |
| Detail | `/complaint/:id` | Full complaint info + status timeline |
| Verify | `/verify` | Confirm/incorrect buttons, auto-verify at 3 |
| Admin | `/admin` | KPI cards, charts, table, status updates |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Backend health check |
| POST | `/nlp/extract` | Extract complaint from text |
| POST | `/complaints` | Create complaint (with duplicate merge) |
| GET | `/complaints` | List complaints (filter by category/status) |
| GET | `/complaints/{id}` | Complaint detail + status history |
| PATCH | `/complaints/{id}/status` | Update status (admin) |
| POST | `/complaints/{id}/verify` | Community verification vote |

## Database

SQLite (`backend/dropfix.db`) with 3 tables:
- `complaints` — id, category, description, language, lat, lng, landmark, landmark_en, urgency, created_at, confidence, report_count, verification_count, priority_score, status
- `status_history` — complaint_id, status, changed_at, changed_by, note
- `verifications` — complaint_id, user_id, vote, created_at (UNIQUE per user per complaint)

## Languages
- **English** (en-IN)
- **Tamil** (ta-IN) — தமிழ்
- **Hindi** (hi-IN) — हिन्दी

All UI strings, voice prompts, and read-backs are translated. Language toggle in header + report page.

## Key Features
- ✅ Voice input with Web Speech API (Chrome/Edge)
- ✅ NLP extraction with confidence scoring
- ✅ Demo mode with keyword fallback (no API key needed)
- ✅ Missing-field loop (asks for landmark if not detected)
- ✅ TTS read-back confirmation before submit
- ✅ GPS + tap-on-map location
- ✅ Duplicate detection (100m radius + same category)
- ✅ Priority scoring (urgency + report_count + days_open)
- ✅ Community verification (auto-verify at 3 confirmations)
- ✅ Admin dashboard with KPI cards, charts, status management
- ✅ Status timeline tracking
- ✅ "Forwarded (simulated)" — never claims real government delivery

## Future Scope
- Telugu, Malayalam, Kannada language support
- WhatsApp and IVR integration
- Whisper STT for offline/better accuracy (stub in `backend/app/services/stt_whisper.py`)
- Heatmap visualization of complaint hotspots
- Push notifications
- Real municipal API integration
- Mobile app (React Native)

## Honest Technical Notes
- Browser speech recognition needs **Chrome/Edge** and internet. Text fallback always available.
- Tamil (ta-IN) accuracy varies — the confirmation step is essential.
- Mic access requires HTTPS (localhost is fine for dev).
- Nominatim geocoding is rate-limited (1 req/sec). GPS or map-tap preferred.
- "Forwarded" status is always labeled as **simulated** — no real government integration.
