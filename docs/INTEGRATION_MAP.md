# Crop Care — Integration Map

How the modules in this repository connect, as verified on 2026-12-07.
"Verified" means exercised over real HTTP against a real PostgreSQL server
(and, for the browser row, from the built Next.js app in a browser).

```
Next.js frontend (frontend/lib/api.ts)
        │  fetch, JSON / multipart, NEXT_PUBLIC_API_URL (default http://127.0.0.1:8000/api/v1)
        ▼
FastAPI  /api/v1  (backend/app)
   ├── /health, /health/db, /health/model
   ├── /predictions ──► validate image ─► ImageStorage (UUID file)
   │                     └─► PostgreSQL `predictions` (pending)
   │                     └─► BackgroundTasks: CropDiseasePredictor
   │                            └─► ModelLoader (Keras .h5 | TorchScript) + manifest
   │                            └─► label → catalogue slug ─► `predictions` (completed/failed)
   ├── /diseases, /diseases/{name} ─► PostgreSQL `diseases` (seeded from data/wheat_diseases.json)
   ├── /recommendations ─► `diseases.treatment` (curated steps, nothing generated)
   └── /chat ─► ChatService: system prompt from `diseases` (incl. treatment)
                 └─► OllamaClient (httpx) ─► Ollama POST /api/chat (OLLAMA_BASE_URL, OLLAMA_MODEL)
                 └─► 503 CHATBOT_UNAVAILABLE if not configured / unreachable (no canned replies)

Not connected: dashboard chat → /chat (frontend still canned), risk_analysis.py advisory, weather/soil telemetry (static UI data)
```

## Connections

| Connection | Request → Response | Status |
|---|---|---|
| Frontend → `GET /health`, `/health/db` | — → `{status, service}` / `{status, database}` | ✅ Verified in browser (dashboard shows "FastAPI: Connected") |
| Frontend → `POST /predictions` | multipart `image` (JPEG/PNG/WebP ≤ 10 MB) → `201 {prediction_id, status, filename}` | ✅ Verified in browser |
| Frontend → `GET /predictions/{id}` (polled by `waitForPrediction`) | → `{status, crop, disease, confidence, error_code, created_at, updated_at}` | ✅ Verified in browser; dashboard/home now show the backend result instead of a hard-coded diagnosis |
| Frontend → `GET /diseases/{name}` | slug / display name → catalogue entry incl. `treatment` | ✅ Verified (`powdery-mildew` resolves to `mildew`) |
| Frontend → `GET /health/model`, `POST /recommendations` | helpers `checkModelHealth`, `getRecommendations` in `api.ts` | ✅ Backend verified; helpers available, not yet used by a page |
| Backend → PostgreSQL | SQLAlchemy 2 + psycopg 3, `DATABASE_URL` | ✅ Alembic `upgrade head`, seeding (twice, idempotent), CRUD verified on a local PostgreSQL server (pgserver) |
| Prediction service → ML model | image bytes → `{disease (catalogue slug), confidence}` | ✅ Serving path verified with an *untrained* stand-in Keras model of the same structure. ❌ Team's trained weights not in repo |
| Model labels → disease catalogue | `catalogue_names` in manifest (built by `scripts/build_model_manifest.py`) | ✅ 14/15 labels map by slug; `smut` → `flag-smut` needs ML-team confirmation |
| Prediction → recommendations | `disease` slug → curated steps | ✅ Verified |
| Backend → Ollama (`POST /chat`) | `{message, disease?, history?}` → `200 {reply, disease, catalogue_sources, model, source: "ollama", generated_at}`; `503 CHATBOT_UNAVAILABLE`; `404 DISEASE_NOT_FOUND`; `422` | 🟡 Implemented and tested with a mocked Ollama (`tests/test_chat.py`). ❌ Not run against a real Ollama/Llama 3 server (Ollama not installed on the dev PC). LangChain not used |
| Frontend dashboard chat → `POST /chat` | see contract below | ❌ Not connected; `handleSendMessage` in `frontend/app/dashboard/page.tsx` still returns canned client-side text (including dosage figures not in the catalogue) |
| `risk_analysis.py` advisory | needs full probability vector | ❌ Not integrated (backend returns top-1 only); script's benchmark figures are simulated |

## Environment variables

| Variable | Used by | Required | Notes |
|---|---|---|---|
| `DATABASE_URL` | backend, Alembic, seed script | Yes | `postgresql+psycopg://USER:PASSWORD@HOST:5432/crop_care` |
| `CORS_ORIGINS` | backend | Yes (default localhost:3000) | Comma-separated; avoid `*` (credentials are allowed) |
| `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB` | backend | No | Defaults `storage/uploads`, `10` |
| `MODEL_ARTIFACT_PATH`, `MODEL_MANIFEST_PATH` | backend | For inference | Empty → predictions stay `pending` |
| `MODEL_DEVICE`, `MODEL_WARMUP` | backend | No | Keras backend: `cpu` only |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | backend | For the chatbot | e.g. `http://localhost:11434`, `llama3`. Either empty → `POST /chat` answers 503 `CHATBOT_UNAVAILABLE` |
| `OLLAMA_TIMEOUT_SECONDS` | backend | No | Default `60` |
| `NEXT_PUBLIC_API_URL` | frontend (build time) | No | Default `http://127.0.0.1:8000/api/v1` |

No external paid API keys are used by any code in the repository (Ollama is a
local, keyless service). The LLM
providers in `docs/LLM_EVALUATION_AND_COST.md` are an evaluation only; none is
called by the code.

## Known gaps (owner in brackets, from git history / README roles)

1. Trained model `clean_finetuned_model.h5` + `clean_classes.json` must be shared outside Git [ML: Sachin / Sahil].
2. Confirm dataset class `Smut` = catalogue `flag-smut` [ML + catalogue].
3. Chatbot (FR-005): backend endpoint done [Prince]; needs a run against a real Ollama + Llama 3 [Prince / Sahil] and the dashboard wired to `POST /chat` [Frontend: Rishabh].
4. Frontend still shows static demo data: initial scan history, weather/soil telemetry, chatbot replies, "SQLite DB" label [Frontend: Rishabh].
5. `render.yaml` uses SQLite on ephemeral disk, `create_all` instead of Alembic, and `CORS_ORIGINS="*"` [Deployment: Rishabh].
6. `risk_analysis.py` benchmark uses simulated predictions; README accuracy/risk figures are not reproducible from committed notebooks (no outputs) [Sachin].

## Chat contract for the frontend (`POST /api/v1/chat`)

Request body (JSON):

```json
{ "message": "How do I control yellow rust?", "disease": "yellow-rust",
  "history": [{ "role": "user", "content": "..." }, { "role": "assistant", "content": "..." }] }
```

- `message` required (1–2000 chars). `disease` optional: pass the `disease` slug of the
  latest completed prediction to focus the answer. `history` optional, oldest first,
  max 10 turns, roles `user` / `assistant` only.
- `200` → show `reply`. `catalogue_sources` lists the catalogue entries the model was given.
- `503 CHATBOT_UNAVAILABLE` → show `error.message` (e.g. "assistant offline"); there is no
  fallback reply in the body, so the UI should not invent one.
- A reply can take many seconds on a CPU-only machine (server timeout default 60 s); show a
  typing indicator. Replies are not streamed.
- The "Llama 3 Assistant" label is accurate only when `model` in the response is a Llama 3
  model; the response's `model` field can be displayed instead.

