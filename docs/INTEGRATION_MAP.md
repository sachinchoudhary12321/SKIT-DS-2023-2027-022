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
   └── /recommendations ─► `diseases.treatment` (curated steps, nothing generated)

Not connected: chatbot (no backend), risk_analysis.py advisory, weather/soil telemetry (static UI data)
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
| Chatbot (LangChain / Llama 3 / Ollama) | — | ❌ No backend code; dashboard chat is canned client-side text |
| `risk_analysis.py` advisory | needs full probability vector | ❌ Not integrated (backend returns top-1 only); script's benchmark figures are simulated |

## Environment variables

| Variable | Used by | Required | Notes |
|---|---|---|---|
| `DATABASE_URL` | backend, Alembic, seed script | Yes | `postgresql+psycopg://USER:PASSWORD@HOST:5432/crop_care` |
| `CORS_ORIGINS` | backend | Yes (default localhost:3000) | Comma-separated; avoid `*` (credentials are allowed) |
| `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB` | backend | No | Defaults `storage/uploads`, `10` |
| `MODEL_ARTIFACT_PATH`, `MODEL_MANIFEST_PATH` | backend | For inference | Empty → predictions stay `pending` |
| `MODEL_DEVICE`, `MODEL_WARMUP` | backend | No | Keras backend: `cpu` only |
| `NEXT_PUBLIC_API_URL` | frontend (build time) | No | Default `http://127.0.0.1:8000/api/v1` |

No external paid API keys are used by any code in the repository. The LLM
providers in `docs/LLM_EVALUATION_AND_COST.md` are an evaluation only; none is
called by the code.

## Known gaps (owner in brackets, from git history / README roles)

1. Trained model `clean_finetuned_model.h5` + `clean_classes.json` must be shared outside Git [ML: Sachin / Sahil].
2. Confirm dataset class `Smut` = catalogue `flag-smut` [ML + catalogue].
3. Chatbot backend (FR-005) [Sahil per README roles; backend endpoint: Prince].
4. Frontend still shows static demo data: initial scan history, weather/soil telemetry, chatbot replies, "SQLite DB" label [Frontend: Rishabh].
5. `render.yaml` uses SQLite on ephemeral disk, `create_all` instead of Alembic, and `CORS_ORIGINS="*"` [Deployment: Rishabh].
6. `risk_analysis.py` benchmark uses simulated predictions; README accuracy/risk figures are not reproducible from committed notebooks (no outputs) [Sachin].
