"""Virtual try-on through the FASHN API (https://docs.fashn.ai), a commercial service.

Compared with IDM-VTON it keeps garment shape, drape and prints more faithfully, handles
tops, bottoms and one-pieces itself, and accepts garment photos either flat-lay or worn by a
model (`garment_photo_type`). It is paid per generated image (1 credit per image on
tryon-v1.6; failed runs are free) and the photos are sent to FASHN.

Flow: POST /v1/run -> prediction id -> poll GET /v1/status/{id} until completed/failed ->
download output[0].
"""

from __future__ import annotations

import base64
import logging
import time
from io import BytesIO

import httpx
from PIL import Image

from app.engines.base import (
    EngineCapabilities,
    EngineError,
    GarmentCategory,
    TryOnEngine,
    TryOnInput,
    TryOnOutput,
)

log = logging.getLogger(__name__)

BASE_URL = "https://api.fashn.ai/v1"
# Error names FASHN reports that are worth trying again later.
_RETRYABLE = {"UnavailableError", "ThirdPartyError", "RateLimitExceeded", "ConcurrencyLimitExceeded",
              "InternalServerError"}


def _data_uri(img: Image.Image) -> str:
    buf = BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _fit(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Return `img` at `size` without stretching: centre-crop to the target aspect, then resize."""
    tw, th = size
    w, h = img.size
    target = tw / th
    if abs(w / h - target) > 0.01:
        if w / h > target:  # too wide
            nw = round(h * target)
            img = img.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:  # too tall
            nh = round(w / target)
            img = img.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    return img.resize(size, Image.LANCZOS)


class FashnEngine(TryOnEngine):
    def __init__(self, api_key: str | None, model_name: str = "tryon-v1.6", mode: str = "balanced",
                 garment_photo_type: str = "auto", timeout_seconds: int = 180, poll_seconds: float = 3.0,
                 base_url: str = BASE_URL, transport: httpx.BaseTransport | None = None):
        self.api_key = api_key
        self.model_name = model_name
        self.mode = mode
        self.garment_photo_type = garment_photo_type
        self.timeout_seconds = timeout_seconds
        self.poll_seconds = poll_seconds
        self.base_url = base_url.rstrip("/")
        self._transport = transport  # tests swap in a fake; None = real network

    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            name="fashn",
            model=f"FASHN {self.model_name}",
            supported_categories=(GarmentCategory.UPPER_BODY, GarmentCategory.LOWER_BODY),
            experimental_categories=(),
            output_resolution=(864, 1296),
            runs_on="FASHN API (remote)",
            notes=(
                "Paid per generated image; failed runs are not charged.",
                "Photos are sent to FASHN; outputs are kept on their CDN for about three days.",
                "Garment photos may be flat-lay or worn by a model.",
            ),
        )

    def is_ready(self) -> bool:
        return bool(self.api_key)

    def load(self) -> None:
        if not self.api_key:
            log.warning("TRYON_ENGINE=fashn but FASHN_API_KEY is not set; try-on will be unavailable")

    # ------------------------------------------------------------------ inference
    def _category(self, request: TryOnInput) -> str:
        if request.category is GarmentCategory.LOWER_BODY:
            return "bottoms"
        if request.category is GarmentCategory.DRESSES or request.mask is not None:
            # Upper-body pieces we draw past the waist (frocks, gowns, kurtis) are one-pieces.
            return "one-pieces"
        return "tops"

    def generate(self, request: TryOnInput) -> TryOnOutput:
        if not self.api_key:
            raise EngineError("FASHN_API_KEY is not set")
        headers = {"Authorization": f"Bearer {self.api_key}"}
        body = {
            "model_name": self.model_name,
            "inputs": {
                "model_image": _data_uri(request.person),
                "garment_image": _data_uri(request.garment),
                "category": self._category(request),
                "garment_photo_type": self.garment_photo_type,
                "mode": self.mode,
                "seed": request.seed,
                "num_samples": 1,
                "output_format": "png",
            },
        }
        with httpx.Client(base_url=self.base_url, headers=headers, timeout=60, transport=self._transport) as http:
            try:
                resp = http.post("/run", json=body)
            except httpx.HTTPError as exc:
                raise EngineError(f"FASHN unreachable: {exc}", retryable=True) from exc
            data = self._json(resp)
            if resp.status_code >= 400 or not data.get("id"):
                name = data.get("error") if isinstance(data.get("error"), str) else "Error"
                raise EngineError(f"FASHN rejected the request ({name}): {data.get('message') or resp.text[:200]}",
                                  retryable=resp.status_code == 429 and name != "OutOfCredits"
                                  or resp.status_code >= 500)
            prediction = data["id"]

            deadline = time.monotonic() + self.timeout_seconds
            while True:
                time.sleep(self.poll_seconds)
                try:
                    status = self._json(http.get(f"/status/{prediction}"))
                except httpx.HTTPError as exc:
                    if time.monotonic() > deadline:
                        raise EngineError(f"FASHN status check failed: {exc}", retryable=True) from exc
                    continue
                state = status.get("status")
                if state == "completed":
                    break
                if state == "failed":
                    err = status.get("error") or {}
                    name, message = err.get("name", "Error"), err.get("message", "")
                    raise EngineError(f"FASHN could not create the try-on ({name}): {message}",
                                      retryable=name in _RETRYABLE)
                if time.monotonic() > deadline:
                    raise EngineError("FASHN did not finish in time", retryable=True)

            outputs = status.get("output") or []
            if not outputs:
                raise EngineError("FASHN finished without an image", retryable=True)
            try:
                # A separate client: the API key is not sent to the CDN.
                with httpx.Client(timeout=60, follow_redirects=True, transport=self._transport) as cdn:
                    img_resp = cdn.get(outputs[0])
                img_resp.raise_for_status()
                with Image.open(BytesIO(img_resp.content)) as out:
                    out.load()
                    image = out.convert("RGB")
            except (httpx.HTTPError, OSError) as exc:
                raise EngineError(f"Could not download the FASHN result: {exc}", retryable=True) from exc

        return TryOnOutput(
            # Back to the photo's own shape (the service pads it to 3:4) without stretching.
            image=_fit(image, request.person.size),
            mask_preview=None,
            metadata={"engine": "fashn", "model": self.model_name, "prediction_id": prediction,
                      "category": body["inputs"]["category"]},
            # When we drew a mask (bottoms, long garments) the shopper's photo is kept outside it,
            # as with the other engines; otherwise FASHN's own result is used as it is.
            mask=request.mask,
        )

    @staticmethod
    def _json(resp: httpx.Response) -> dict:
        try:
            data = resp.json()
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}
