# willow_ai — Virtual Try-On service

A standalone Python (FastAPI) service that runs **IDM-VTON** to show a user wearing a Willow
product. It talks to the existing Spring Boot backend only through REST
(`GET /api/products/{id}`) and never touches the database or the other apps.

* Model analysis and limits: [docs/idm-vton-analysis.md](docs/idm-vton-analysis.md)
* Future 3D avatar options: [docs/3d-avatar-research.md](docs/3d-avatar-research.md)

> **Licence:** IDM-VTON code and weights are **CC BY-NC-SA 4.0 (non-commercial)**.

## Quick start (any machine, no GPU)

```bash
cd willow_ai
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on Linux/macOS)
pip install -r requirements.txt
cp .env.example .env              # defaults: TRYON_ENGINE=hf_space, Willow API on :8080
uvicorn app.main:app --port 8000
```

Interactive API docs: <http://localhost:8000/docs>

With `TRYON_ENGINE=hf_space` inference runs on the official IDM-VTON Hugging Face Space.
It's real model output, but photos are uploaded to Hugging Face and the queue is shared, so it's
**for development only.** Set `HF_TOKEN` to use your own ZeroGPU quota.

## FASHN API (`TRYON_ENGINE=fashn`)

A commercial try-on service (https://docs.fashn.ai): more faithful garment shape, drape and
prints than IDM-VTON, does tops, bottoms and one-pieces itself, and accepts garment photos worn
by a model as well as flat-lays. Paid per generated image (1 credit per image on `tryon-v1.6`;
failed runs are free); photos are sent to FASHN. Set in `.env`:

```
TRYON_ENGINE=fashn
FASHN_API_KEY=...            # from https://app.fashn.ai/api
FASHN_MODE=balanced          # performance | balanced | quality
```

Compare engines on your own products before switching (the backend must be running):

```bash
python -m scripts.compare_engines --photo me.jpg --products 1007 1004 1000
```

It saves `outputs/compare/product_<id>.png`: your photo | garment | one column per engine.

## Running on your own GPU (`TRYON_ENGINE=local`)

Needs an NVIDIA GPU with ~16–24 GB VRAM (A10G, L4, RTX 4090, A100), Linux or WSL2, Python 3.10.

```bash
git clone https://github.com/yisol/IDM-VTON third_party/IDM-VTON
# Download the preprocessing checkpoints into third_party/IDM-VTON/ckpt/ from
# https://huggingface.co/spaces/yisol/IDM-VTON/tree/main/ckpt
#   ckpt/densepose/model_final_162be9.pkl
#   ckpt/humanparsing/parsing_atr.onnx, parsing_lip.onnx
#   ckpt/openpose/ckpts/body_pose_model.pth
pip install torch==2.0.1 torchvision==0.15.2 --index-url https://download.pytorch.org/whl/cu118
pip install -r requirements.txt -r requirements-gpu.txt
# detectron2/densepose are vendored in IDM-VTON/gradio_demo, no separate install needed
# .env: TRYON_ENGINE=local
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Diffusion weights (`yisol/IDM-VTON`, ~20 GB) download from Hugging Face on first start.
The service refuses to start if the repo/checkpoints/GPU are missing, with a message
saying exactly what's wrong. *This engine mirrors the official inference code but has not
been run on this development laptop (no NVIDIA GPU).*

## Accuracy: what happens around the model

IDM-VTON regenerates the whole picture at 768×1024, so on its own it stretches photos and lets
everything drift. The service fixes that around the model (`app/services/images.py`):

1. **Garment photo**: the product's **try-on photo** (sellers add it in the dashboard: garment
   alone, front, plain background) is used if there is one, else the cover photo. A plain backdrop
   is removed, the garment is cropped, centred on white and padded to 3:4. Busy backgrounds are
   only removed if the optional `rembg` package is installed (`pip install rembg`).
2. **Person photo**: padded to 3:4, never stretched.
3. **Caption**: colour, material and name, plus sleeves, neckline and fit read from the product.
4. **Only the garment changes**: the result keeps the shopper's original photo everywhere outside
   the garment area, so trying on a top leaves their pants, face, hands and background
   pixel-for-pixel the same (and vice versa for pants). The local engine also excludes the other
   garment, legs, head and hair by human parsing.
5. **Long tops and frocks** (`app/services/body.py`): IDM-VTON's automatic mask stops at the
   waistband, which tucks every long top in. When a top is longer than the waist, the service finds
   body keypoints with MediaPipe Pose (CPU; the ~9 MB model downloads to `models/` on first use)
   and draws the mask itself, from the shoulders down to the hem (hip, mid-thigh, knee, mid-calf or
   ankle), flaring for dresses and keeping the face, neck and hands. Lengths (body position, flare, keywords, photo-shape
   threshold) come from the backend's `garment_lengths` table via `GET /api/catalog/config`, re-read
   every minute; which products can be tried on comes from each product's `tryOnRegion`. The length comes from the
   seller's "Garment length" setting, else the subcategory's usual length (Maxi Dresses = ankle,
   Kurtis = knee, ... from the backend's category tree), else words in the product name/description ("long frock",
   "maxi", "kurti", "side cut"…), else the garment photo's proportions. Without a usable pose it
   falls back to the automatic mask.

Turn these off with `CLEAN_GARMENT_BACKGROUND=false`, `KEEP_REST_OF_PHOTO=false` or
`LONG_GARMENT_MASK=false`.

## REST API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Liveness + engine readiness |
| `GET` | `/api/v1/tryon/capabilities` | Engine, supported categories, and which Willow `ProductType`s can be tried on |
| `POST` | `/api/v1/tryon/jobs` | **Start a try-on** (202 + `job_id`). Recommended: inference takes 15 s – minutes |
| `GET` | `/api/v1/tryon/jobs/{job_id}` | Poll: `queued` → `running` → `succeeded` / `failed` |
| `POST` | `/api/v1/tryon` | Same inputs, waits for the result (handy for testing) |
| `GET` | `/api/v1/tryon/results/{id}.png` | Generated image (`{id}_mask.png` = masked input) |

**Form fields** (multipart) for `POST /jobs` and `POST /tryon`:

| Field | Required | Notes |
|---|---|---|
| `person_image` | yes | Full-body / upper-body photo, JPEG/PNG/WEBP, ≤ `MAX_UPLOAD_MB` |
| `product_id` | one of | Willow product; garment image + caption come from the catalogue |
| `garment_image` | one of | Any garment photo instead of a product |
| `product_image_index` | no | Which product image to use (default 0) |
| `category` | no | `upper_body` (default) / `lower_body` / `dresses`, only with `garment_image` |
| `garment_description` | no | Overrides the auto caption (e.g. "white linen shirt") |
| `denoise_steps` | no | 1–50, default 30 |
| `seed` | no | Default 42; same inputs + seed → same image |
| `auto_crop` | no | Centre-crop the person photo to 3:4 first |

```bash
curl -F person_image=@me.jpg -F product_id=1002 http://localhost:8000/api/v1/tryon/jobs
curl http://localhost:8000/api/v1/tryon/jobs/<job_id>
```

Errors: `422` invalid input / unsupported product type, `404` unknown product or job,
`502` engine failure, `503` temporary (queue/quota/timeout, safe to retry; `retryable: true`).

### Willow product mapping

| `ProductType` | IDM-VTON category | Status |
|---|---|---|
| `TOP` | `upper_body` | Supported |
| `PANTS` | `lower_body` | Experimental, `local` engine + `ALLOW_EXPERIMENTAL_CATEGORIES=true` |
| `SHOES`, `BAG`, `ACCESSORY` | none | Not supported (422) |

The frontend can call `/capabilities` to decide where to show a "Try it on" button.

## Spring Boot integration

The frontend never calls this service directly. `willow_be` sits in front of it:

```
React ──► willow_be  /api/account/tryon/**  (signed-in shopper, CustomerAuthInterceptor)
              │  POST /api/v1/tryon/jobs ─► willow_ai ─► GET /api/products/{id} (back to willow_be)
              │  GET  /api/v1/tryon/jobs/{id}      (polled when the shopper polls)
              │  GET  /api/v1/tryon/results/{id}.png → copied to willow_be/uploads/tryon/
              └► virtual_tryons table (db/10_virtual_tryon.sql)
```

* Java side: `TryOnController`, `TryOnInfoController`, `TryOnService`, `TryOnAiClient`,
  `VirtualTryOn` entity. Endpoints are listed in `willow_be/README.md`.
* Config: `willow.ai.base-url` (env `WILLOW_AI_URL`) in `willow_be/application.properties`.
* `willow_be` copies the finished image, so this service's 24 h result cleanup doesn't affect
  shoppers' history.
* If this service is down, `GET /api/tryon/capabilities` reports `available: false` and starting a
  try-on returns 503. Nothing else in Willow is affected.

The API contract is stable regardless of engine, so switching from `hf_space` to `local` needs no
Java or React changes.

## Privacy

* Uploaded person photos are processed in memory and never written to disk by this service.
* Results are deleted after `RESULT_TTL_HOURS` (default 24).
* The `hf_space` engine sends photos to Hugging Face. Don't use it with real customer photos.

## Project layout

```
app/
  main.py               app factory, CORS, error mapping
  config.py             settings (.env)
  api/                  routes + response schemas
  engines/              base.py (contract), hf_space.py, local_idm.py, factory.py
  services/             catalog (Willow API), garments (mapping), images, storage, tryon_service (jobs)
tests/                  API tests (pytest)
docs/                   model analysis, 3D avatar research
```

Adding another model = one new `TryOnEngine` subclass + one line in `engines/factory.py`.

```bash
pytest -q
```
