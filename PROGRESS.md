# DropFix Build Progress

## Status: ✅ All phases complete

### Phase 0: Skeleton + Seed — ✅ DONE
- [x] Vite + React + TS + Tailwind frontend
- [x] FastAPI + SQLite backend
- [x] Schema: complaints, status_history, verifications tables
- [x] GET /health endpoint + CORS
- [x] seed.py with 20 Chennai complaints
- [x] i18n: en.json, ta.json, hi.json
- [x] Frontend calls /health
- Commit: `d136303 phase 0: skeleton + seed`

### Phase 1: Voice + TTS — ✅ DONE
- [x] useSpeech hook (en-IN, ta-IN, hi-IN)
- [x] useTTS hook with voiceschanged + text fallback
- [x] Report page with big mic button
- [x] Language toggle (3 buttons)
- [x] Live transcript display
- [x] Text-entry fallback
- Commit: `c9c4adb phase 1: voice capture + tts`

### Phase 2: NLP Extraction — ✅ DONE
- [x] POST /nlp/extract endpoint
- [x] Keyword fallback (DEMO_MODE) for EN/TA/HI/Tanglish/Hinglish
- [x] LLM live mode (OpenAI + Gemini)
- [x] "simulated": true flag in demo mode
- [x] Never guesses missing landmark
- [x] Landmark translation map (Tamil/Hindi → English)
- Commit: `a98fecc phase 2: NLP extraction + demo mode`

### Phase 3-5: Backend CRUD + Duplicates — ✅ DONE
- [x] POST /complaints (create with duplicate merge)
- [x] GET /complaints (list + filters)
- [x] GET /complaints/{id} (detail + history)
- [x] PATCH /complaints/{id}/status (admin)
- [x] POST /complaints/{id}/verify (community)
- [x] Haversine duplicate detection (100m)
- [x] Priority score = urgency + report_count*2 + days_open
- [x] Whisper STT stub
- Commit: `4a76704 phase 3-5: complaints CRUD, duplicate merge, priority scoring`

### Phase 3-8: Frontend Pages — ✅ DONE
- [x] ReportPage: multi-step flow (input → extract → landmark → location → confirm → submit)
- [x] MapPage: Leaflet + OSM, status-colored markers, filters
- [x] ComplaintDetailPage: fields + status timeline
- [x] AdminPage: KPI cards, PieChart, BarChart, table, status updates
- [x] VerifyPage: confirm/incorrect buttons, one per user
- [x] Landing page with hero + feature cards
- [x] WaveformAnimation component
- [x] i18n: all keys for EN/TA/HI (146 keys each)
- [x] react-leaflet installed
- Commit: `f095fd7 phase 3-8: full report flow, map, detail, admin, verify, landing page`

### Phase 9: README + Docs — ✅ DONE
- [x] README.md with install steps, demo credentials, architecture, future scope
- [x] .env.example with all config options
- [x] This progress file
- Commit: `phase 9: docs + final`

## Remaining / Not Built
- [ ] Heatmap visualization (nice-to-have, dropped for time)
- [ ] Push notifications (nice-to-have, dropped for time)
- [ ] Whisper STT integration (stub file exists at backend/app/services/stt_whisper.py)
- [ ] Real municipal API integration (future scope)

## Git Log
```
phase 9: docs + final
phase 3-8: full report flow, map, detail, admin, verify, landing page
phase 3-5: complaints CRUD, duplicate merge, priority scoring
phase 2: NLP extraction + demo mode
phase 1: voice capture + tts
phase 0: skeleton + seed
```
