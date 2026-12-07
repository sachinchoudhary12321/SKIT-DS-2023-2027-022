# Crop Care Crop — Backend (REST API v1)

FastAPI backend for **Crop Care Crop**, an AI-powered crop disease detection
and recommendation system (final-year project).

## Status (System Integration — December 2026)

| Feature | Status |
|---|---|
| `GET /api/v1/health` | ✅ Service liveness |
| `GET /api/v1/health/db` | ✅ Runs `SELECT 1` against the database |
| `GET /api/v1/health/model` | ✅ Reports whether a trained model is configured / loaded (and why not) |
| `POST /api/v1/predictions` (image upload) | ✅ Validates, stores image, persists a `pending` record, schedules background inference |
| `GET /api/v1/predictions/{id}` | ✅ `pending` → `processing` → `completed` / `failed` (with `error_code`) |
| `GET /api/v1/diseases` | ✅ Lists the whole catalogue |
| `GET /api/v1/diseases/{name}` | ✅ Catalogue entry incl. `treatment`; slug, display name or slugified display name |
| `POST /api/v1/recommendations` | ✅ Curated treatment steps from the catalogue (404 if not catalogued; nothing generated) |
| PostgreSQL + Alembic | ✅ `0001`/`0002` migrations and seeding verified against a real PostgreSQL server |
| Disease catalogue seeding | ✅ `scripts.seed_diseases` imports all 15 entries **including treatment steps** |
| ML model loader / predictor | ✅ Keras `.h5`/`.keras` (team model format) and TorchScript; manifest-driven |
| Trained model weights | ❌ **Not in the repository** — predictions stay `pending` until the ML team provides `clean_finetuned_model.h5` + `clean_classes.json` |
| `POST /api/v1/chat` (agronomy chatbot, FR-005) | 🟡 Implemented: Ollama over HTTP, prompt grounded on the disease catalogue, 503 `CHATBOT_UNAVAILABLE` when Ollama is not configured/reachable. Tested with a mocked Ollama only — **not yet run against a real Ollama/Llama 3 server** |

**No fake predictions and no fake database data anywhere.**

## Run it

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env                 # Linux/macOS: cp .env.example .env
```

### PostgreSQL Setup
1. Create the database:
   ```sql
   CREATE DATABASE crop_care;
   ```
2. Configure `.env`:
   ```dotenv
   DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/crop_care
   DB_ECHO=false
   ```
3. Run migrations:
   ```bash
   alembic upgrade head
   ```
4. Seed the authoritative disease catalogue (15 wheat classes):
   ```bash
   # Dry-run validation
   python -m scripts.seed_diseases data/wheat_diseases.json --dry-run

   # Idempotent database import
   python -m scripts.seed_diseases data/wheat_diseases.json
   ```
5. Start the server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## ML Inference Configuration

### 1. Connecting the team's trained model (Keras MobileNetV2)

`model_development.ipynb` saves `clean_finetuned_model.h5` and `clean_classes.json`.
Neither file is committed (large binaries); copy them to a folder outside Git, then:

```bash
pip install -r requirements-ml.txt            # TensorFlow / Keras, numpy, pillow

# Build the manifest. 'smut' (dataset class) has no catalogue slug of its own;
# the catalogue entry is 'flag-smut'. Confirm this with the ML team before using the alias.
python -m scripts.build_model_manifest C:\crop-care\models\clean_classes.json ^
    --alias smut=flag-smut --output C:\crop-care\models\model_manifest.json
```

```dotenv
MODEL_ARTIFACT_PATH=C:\crop-care\models\clean_finetuned_model.h5
MODEL_MANIFEST_PATH=C:\crop-care\models\model_manifest.json
MODEL_DEVICE=cpu
MODEL_WARMUP=true
```

Check `GET /api/v1/health/model` → `{"configured": true, "available": true}`.

Notes:
- Preprocessing matches the notebook: RGB, 224×224 bilinear resize, pixels / 255
  (the model's own `Lambda` layer rescales to [-1, 1]); the softmax head means
  `output_activation: "none"`.
- The model's `Lambda` layer requires loading with `safe_mode=False`. Only load
  model files from the team — never from untrusted sources.
- A `Lambda` layer stores Python bytecode. If loading fails with a different
  Python version than the one used for training, re-save the model as `.keras`
  from the same Python version as the backend.

### 2. Manifest format

```json
{
  "artifact_format": "keras_image_classifier",
  "class_labels": ["aphid", "black rust", "..."],
  "input": {"width": 224, "height": 224, "mean": [0, 0, 0], "std": [1, 1, 1]},
  "output_activation": "none",
  "catalogue_names": {"black rust": "black-rust", "smut": "flag-smut"}
}
```

- `artifact_format`: `keras_image_classifier` (`.h5`/`.keras`, CPU) or
  `torchscript_image_classifier` (TorchScript, needs PyTorch).
- `class_labels`: labels in model output order.
- `catalogue_names`: model label → disease catalogue slug (labels not listed are stored as-is).

### 3. Safe Unavailable Behavior
- If either path is empty or files are missing, inference is disabled. Predictions remain in `pending` state; no fabricated diagnoses or synthetic disease labels are ever written to the database.
- If inference encounters an internal model failure, the record transitions to `failed` with error code `MODEL_INFERENCE_ERROR`.

### 4. Background Processing Note
FastAPI `BackgroundTasks` executes in-process. In this milestone, tasks are not persisted across process restarts (durable Celery/Redis queue can be integrated in future phases).

## Agronomy Chatbot (Ollama)

`POST /api/v1/chat` answers farmers' questions with a local Ollama model
(Llama 3 by default). It calls Ollama's HTTP API (`POST {OLLAMA_BASE_URL}/api/chat`,
non-streaming) directly with `httpx`; LangChain is not used.

### Configuration

```bash
# 1. Install Ollama (https://ollama.com), then:
ollama pull llama3
# 2. In backend/.env:
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3
OLLAMA_TIMEOUT_SECONDS=60   # optional
```

Leave `OLLAMA_BASE_URL` or `OLLAMA_MODEL` empty to keep the chatbot disabled.

### Contract

Request:

```json
{
  "message": "How do I control yellow rust?",
  "disease": "yellow-rust",
  "history": [
    { "role": "user", "content": "My wheat leaves have yellow stripes." },
    { "role": "assistant", "content": "..." }
  ]
}
```

- `message` — required, 1–2000 characters.
- `disease` — optional catalogue slug or display name (e.g. the `disease` of the latest
  completed prediction). Unknown → `404 DISEASE_NOT_FOUND`.
- `history` — optional earlier turns, oldest first, at most 10; roles `user` / `assistant` only.

Response `200`:

```json
{
  "reply": "…model text…",
  "disease": "yellow-rust",
  "catalogue_sources": ["aphid", "black-rust", "…"],
  "model": "llama3",
  "source": "ollama",
  "generated_at": "2026-12-07T10:00:00Z"
}
```

Errors use the standard envelope: `503 CHATBOT_UNAVAILABLE` (Ollama not configured,
unreachable, timed out, model not pulled, or malformed/empty reply), `404 DISEASE_NOT_FOUND`,
`422 VALIDATION_ERROR`. On 503 the body contains only the error — no fallback reply.

### Grounding and its limits

The server builds the system prompt from the `diseases` table (description, symptoms,
causes, severity and curated `treatment` steps of every entry). The prompt tells the
model to give treatment, product and dosage advice only from that data, and to say so
and refer the farmer to the product label or an extension officer when the catalogue
has no dosage. The catalogue's treatment steps currently name products but contain
**no dosage figures or application rates**. This restriction is enforced by the prompt only; the model's output is
not post-checked, so an LLM can still disobey it. With an empty catalogue the prompt
forbids product advice altogether.

## Test it

```bash
pytest -v
```

Tests run against isolated SQLite files in pytest's `tmp_path`; no live PostgreSQL
or trained weights are needed. `tests/test_keras_inference.py` builds a tiny
*untrained* Keras model with the notebook's structure and runs real inference
through the loader and API (skipped when TensorFlow is not installed). These
tests verify the serving path, **not** model accuracy.

`tests/test_chat.py` replaces Ollama with `httpx.MockTransport` (plus one connection to a
closed local port), so it checks request shape, catalogue grounding and the 503 behaviour,
**not** the quality of real Llama 3 answers.

## Architecture

```
HTTP request
   │
   ▼
routes (HTTP only) ──► services (business logic) ──► repositories (data access)
                          │                              ├── SqlPredictionRepository (SQLAlchemy 2.x)
                          │                              └── SqlDiseaseRepository (SQLAlchemy 2.x)
                          ├── storage  (safe UUID-named image files, with rollback cleanup)
                          ├── ml       (ModelLoader + CropDiseasePredictor)
                          └── clients  (OllamaClient — httpx call to Ollama /api/chat)

schemas  = public API contract (Pydantic v2)
models   = SQLAlchemy ORM models (app/models/prediction.py, app/models/disease.py)
domain   = internal records/enums shared across layers
database = SQLAlchemy engine, sessionmaker, Alembic environment
core     = config, logging, errors, middleware
```

### Error envelope (every failing request)

```json
{ "error": { "code": "INVALID_IMAGE", "message": "...", "details": null } }
```

| Code | HTTP | Meaning |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Malformed request / path param / missing multipart field |
| `INVALID_IMAGE` | 415 | Not a supported image (content type or file signature) |
| `FILE_TOO_LARGE` | 413 | Exceeds `MAX_UPLOAD_SIZE_MB` |
| `PREDICTION_NOT_FOUND` | 404 | Unknown prediction id |
| `DISEASE_NOT_FOUND` | 404 | Unknown disease name (also for recommendations and chat `disease`) |
| `MODEL_NOT_AVAILABLE` | 503 | Predictor called before ML integration |
| `CHATBOT_UNAVAILABLE` | 503 | Ollama not configured, unreachable, timed out, or returned an unusable reply |
| `DATABASE_NOT_CONFIGURED` | 503 | `DATABASE_URL` is missing |
| `DATABASE_UNAVAILABLE` | 503 | Database ping failed |
| `PERSISTENCE_ERROR` | 500 | Database write failure (sanitized message) |
| `STORAGE_ERROR` | 500 | Disk failure (no paths leaked to clients) |
| `INTERNAL_ERROR` | 500 | Unexpected error (logged server-side) |

## Supported Disease Catalogue (15 Classes)

The catalogue seeds from `data/wheat_diseases.json`, derived from the project's agronomic pathology specification:
1. Aphid (`aphid`)
2. Black Rust (`black-rust`)
3. Wheat Blast (`blast`)
4. Brown Rust (`brown-rust`)
5. Common Root Rot (`common-root-rot`)
6. Flag Smut (`flag-smut`)
7. Fusarium Head Blight (`fusarium-head-blight`)
8. Healthy Control (`healthy`)
9. Leaf Blight (`leaf-blight`)
10. Powdery Mildew (`mildew`)
11. Wheat Curl Mite (`mite`)
12. Septoria Leaf Blotch (`septoria`)
13. Wheat Stem Fly (`stem-fly`)
14. Tan Spot (`tan-spot`)
15. Yellow Rust (`yellow-rust`)

## Next tasks

1. **Trained model** — ML team to share `clean_finetuned_model.h5` + `clean_classes.json`
   (and confirm the `smut` → `flag-smut` mapping); see "ML Inference Configuration".
2. **Chatbot** — run `POST /api/v1/chat` against a real Ollama + Llama 3 server (only
   tested with a mocked Ollama so far), and connect the dashboard chat to it (frontend).
3. **Risk advisory** — `risk_analysis.py`'s `diagnose_with_risk_advisory()` needs the
   full probability vector; expose top-k probabilities before integrating it.

See `../docs/INTEGRATION_MAP.md` for how the modules connect and what is still open.
