# DropFix Build Progress & Status

Last updated: 2026-11-28
Repository: `e:\dropfix` (`origin/main`: `https://github.com/gour4v97/DropFix.git`)
Latest pushed commit: `95ee807` (all commits on `main` are pushed to `origin/main`; working tree clean)

---

## Completed Till Now

### Phase 0: Skeleton + Seed — Done (`d136303`)
- Vite + React 19 + TypeScript + Tailwind CSS v4 frontend (`frontend/`)
- FastAPI + SQLite (`backend/dropfix.db`) backend (`backend/app/db.py`, `backend/app/main.py`)
- SQLite tables: `complaints`, `status_history`, `verifications`
- `GET /health` endpoint + CORS
- `backend/seed.py` inserting 20 realistic Chennai water complaints with mixed statuses
- Single-source language config `frontend/src/i18n/langs.ts` (`en`, `ta`, `hi`) + `en.json`, `ta.json`, `hi.json`
- Backend smoke tests: `backend/tests/test_phase0.py`

### Phase 1: Voice Capture + TTS — Done (`c9c4adb`, hardened in `2bc09ff`, `b312a36`)
- `frontend/src/hooks/useSpeech.ts` (Web Speech API for `en-IN`, `ta-IN`, `hi-IN`)
- `frontend/src/hooks/useTTS.ts` (`speechSynthesis` with `voiceschanged` + text fallback + cancel reset)
- `frontend/src/pages/ReportPage.tsx` with mic button, 3-language toggle, live transcript, text-entry fallback
- Home health card on landing page (`frontend/src/App.tsx`)

### Phase 2: NLP Extraction + Demo Mode — Done (`a98fecc`, hardened in `2bc09ff`)
- `POST /nlp/extract` (`backend/app/routers/nlp.py`, `backend/app/services/nlp.py`)
- Keyword fallback (`DEMO_MODE=true` or no API key) for EN / TA / HI / Tanglish / Hinglish, labeled `"simulated": true`
- Live LLM mode supporting OpenAI and Gemini via env vars
- Never guesses missing landmarks (lists `"landmark"` in `missing`)
- Tamil/Hindi -> English landmark translation map
- Unit tests: `backend/tests/test_nlp.py`

### Phase 3–5: Backend CRUD, Duplicate Merge, Priority — Done (`4a76704`, hardened in `408b15f`)
- `backend/app/routers/complaints.py`:
  - `POST /complaints` (duplicate merge within 100 m haversine + same category + open status)
  - `GET /complaints` (category/status filters, priority sorting)
  - `GET /complaints/{id}` (detail + `status_history`)
  - `PATCH /complaints/{id}/status` (admin status update + history entry)
  - `POST /complaints/{id}/verify` (community verification, 409 on duplicate user vote, auto-verify at 3 confirmations)
  - `GET /complaints/{id}/history`
- `backend/app/services/duplicate.py` (haversine distance + matching)
- `backend/app/services/priority.py` (`urgency_weight + report_count * 2 + days_open`)
- `backend/app/services/stt_whisper.py` (stub for future Whisper STT)
- Unit tests: `backend/tests/test_complaints_submit.py`

### Phase 3–8: Frontend Pages & Styling — Done (`f095fd7`, hardened in `408b15f`, `b312a36`)
- `frontend/src/pages/ReportPage.tsx` + `frontend/src/components/LocationMap.tsx` + `frontend/src/components/WaveformAnimation.tsx`:
  - Multi-step flow: input -> extraction -> missing landmark prompt -> GPS/tap-on-map location -> TTS read-back confirmation -> submit -> ID + merge notice
- `frontend/src/pages/MapPage.tsx`: Leaflet + OSM, status-colored markers, category/status filters, detail popup
- `frontend/src/pages/ComplaintDetailPage.tsx`: complaint fields + `status_history` timeline
- `frontend/src/pages/AdminPage.tsx`: demo admin mode, KPI cards, Recharts PieChart + BarChart, filterable/sortable table, status updates (`Forwarded (simulated)`)
- `frontend/src/pages/VerifyPage.tsx`: unverified complaints list, Confirm / Incorrect buttons
- `frontend/src/App.tsx`: Landing page (hero, feature cards, health status, navigation)
- `frontend/index.html`: Noto Sans, Noto Sans Tamil, Noto Sans Devanagari fonts + favicon

### Phase 9: Docs & Config — Done (`5d406ce`)
- `README.md`: architecture, setup, demo credentials, API endpoints, future scope, technical notes
- `.env.example`: `DEMO_MODE`, `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, `CORS_ORIGINS`, `DATABASE_PATH`

### E2E Test Suite (tracked in `tests_e2e/`, pushed to GitHub)
- Tier 1 (`tests_e2e/tier1/`), Tier 2 (`tests_e2e/tier2/`), Tier 3 (`tests_e2e/tier3/`), Tier 4 (`tests_e2e/tier4/`), plus helpers (`tests_e2e/helpers/`)

---

## Remaining / Pending

### Verification & Polish Items
- [x] Full verification pass on Map, Detail, Verify and Admin pages against `tests_e2e/` (`edfd04d`, `a3a09de`, `95ee807`)
- [x] `tests_e2e/` committed and pushed
- [ ] Final manual run before submission: `pytest` (backend + e2e) and `npm run build`

### Nice-to-Have / Future Scope (intentionally skipped for 1-day scope)
- [ ] Heatmap visualization of complaint hotspots
- [ ] In-app / push notifications feed
- [ ] Whisper STT integration (stub exists at `backend/app/services/stt_whisper.py`)
- [ ] Additional languages (Telugu, Malayalam, Kannada), WhatsApp / IVR, real municipal integration
- [ ] Backup demo video & live pitch rehearsal (manual)

---

## Git Commit History
```
95ee807 fix: confirm-only verification count, clean merge timeline, live priority
edfd04d fix: e2e verification pass
a3a09de fix: readme typo, error handling, 404 route
b312a36 m3: fix map unmount race, tts cancel reset, mic stop, favicon
408b15f m3: verify and harden report flow, duplicate merge, priority score
2bc09ff m2: align phase 1-2 contracts, restore home health card, add test_nlp
5d406ce phase 9: docs + final
f095fd7 phase 3-8: full report flow, map, detail, admin, verify, landing page
4a76704 phase 3-5: complaints CRUD, duplicate merge, priority scoring
a98fecc phase 2: NLP extraction + demo mode
c9c4adb phase 1: voice capture + tts
d136303 phase 0: skeleton + seed
```
