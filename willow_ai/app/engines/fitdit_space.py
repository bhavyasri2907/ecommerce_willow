"""FitDiT via its official Hugging Face Space (BoyuanJiang/FitDiT). Free to use.

FitDiT (2024) is a diffusion-transformer try-on model built to keep garment texture, prints and
shape; on Willow's products it is clearly more faithful than IDM-VTON. Like the hf_space engine it
runs on shared ZeroGPU hardware, so requests queue and are limited per user per day (set HF_TOKEN
for your own quota) and photos are uploaded to Hugging Face. Check the model's licence before
commercial use.

The Space works in two steps:
  1. /generate_mask(person, category) -> (mask editor, pose image)
  2. /process(person, garment, mask editor, pose image, steps, guidance, seed, n, resolution)
When this service drew its own mask (bottoms, garments longer than the waist) that mask replaces
the Space's own in step 2. Either way the mask is returned so the shopper's photo is kept outside it.
"""

from __future__ import annotations

import logging
import tempfile
import threading
import time
from pathlib import Path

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

_QUOTA_HINTS = ("quota", "exceeded", "queue", "too many", "rate limit", "gpu", "timed out", "timeout",
                "connection", "forcibly closed", "cancel", "disconnect")
# Dropped or cancelled connections to the shared Space are usually one-off: try once more.
RETRIES = 1
RETRY_WAIT_SECONDS = 3
WIDTH, HEIGHT = 768, 1024


class FitDiTSpaceEngine(TryOnEngine):
    def __init__(self, space_id: str = "BoyuanJiang/FitDiT", token: str | None = None,
                 timeout_seconds: int = 600, steps: int = 20, guidance: float = 2.0,
                 resolution: str = "768x1024"):
        self.space_id = space_id
        self.token = token
        self.timeout_seconds = timeout_seconds
        self.steps = steps
        self.guidance = guidance
        self.resolution = resolution
        self._client = None
        self._lock = threading.Lock()

    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            name="fitdit_space",
            model=f"FitDiT (Hugging Face Space {self.space_id})",
            supported_categories=(GarmentCategory.UPPER_BODY, GarmentCategory.LOWER_BODY),
            experimental_categories=(),
            output_resolution=(WIDTH, HEIGHT),
            runs_on="Hugging Face ZeroGPU (remote)",
            notes=(
                "Free; limited GPU time per user per day (set HF_TOKEN for your own quota).",
                "Photos are uploaded to Hugging Face. Check the model licence before commercial use.",
            ),
        )

    def _get_client(self):
        with self._lock:
            if self._client is None:
                try:
                    import httpx
                    from gradio_client import Client

                    self._client = Client(
                        self.space_id, token=self.token, verbose=False,
                        httpx_kwargs={"timeout": httpx.Timeout(self.timeout_seconds, connect=30.0)},
                    )
                except Exception as exc:
                    raise EngineError(f"Could not reach Space {self.space_id}: {exc}", retryable=True) from exc
            return self._client

    @staticmethod
    def _category(request: TryOnInput) -> str:
        if request.category is GarmentCategory.LOWER_BODY:
            return "Lower-body"
        if request.category is GarmentCategory.DRESSES or request.mask is not None:
            # Upper-body pieces drawn past the waist (frocks, kurtis, gowns) are dress-shaped.
            return "Dresses"
        return "Upper-body"

    def generate(self, request: TryOnInput) -> TryOnOutput:
        """One try-on, retried once after a dropped or cancelled connection (not after a used-up
        GPU quota: waiting a few seconds doesn't bring that back)."""
        for attempt in range(RETRIES + 1):
            try:
                return self._generate_once(request)
            except EngineError as exc:
                quota = "quota" in str(exc).lower()
                if not exc.retryable or quota or attempt == RETRIES:
                    raise
                log.warning("FitDiT attempt %d failed (%s); retrying", attempt + 1, exc)
                with self._lock:
                    self._client = None  # reconnect: the old connection may be the broken part
                time.sleep(RETRY_WAIT_SECONDS)
        raise AssertionError("unreachable")

    def _generate_once(self, request: TryOnInput) -> TryOnOutput:
        from gradio_client import handle_file

        client = self._get_client()
        category = self._category(request)
        with tempfile.TemporaryDirectory(prefix="willow_fitdit_") as tmp:
            tmp = Path(tmp)
            person = request.person.convert("RGB").resize((WIDTH, HEIGHT), Image.LANCZOS)
            person_path, garment_path = tmp / "person.png", tmp / "garment.png"
            person.save(person_path)
            request.garment.convert("RGB").save(garment_path)

            try:
                editor, pose = client.predict(handle_file(str(person_path)), category, 0, 0, 0, 0,
                                              api_name="/generate_mask")
                layer_path = (editor.get("layers") or [None])[0]
                if not layer_path:
                    raise EngineError("FitDiT returned no mask")
                with Image.open(layer_path) as layer_img:
                    layer = layer_img.convert("RGBA").resize((WIDTH, HEIGHT))

                if request.mask is not None:
                    # Our own drawn area (bottoms / long garments) replaces FitDiT's.
                    ours = request.mask.convert("L").resize((WIDTH, HEIGHT))
                    paint = layer.getpixel(layer.getbbox()[:2]) if layer.getbbox() else (255, 255, 255, 255)
                    layer = Image.new("RGBA", (WIDTH, HEIGHT), paint[:3] + (0,))
                    layer.putalpha(ours)
                mask = layer.split()[-1]

                layer_file, composite_file = tmp / "layer.png", tmp / "composite.png"
                layer.save(layer_file)
                composite = person.convert("RGBA")
                composite.alpha_composite(layer)
                composite.convert("RGB").save(composite_file)
                editor_in = {
                    "background": handle_file(str(person_path)),
                    "layers": [handle_file(str(layer_file))],
                    "composite": handle_file(str(composite_file)),
                    "id": editor.get("id"),
                }
                result = client.predict(handle_file(str(person_path)), handle_file(str(garment_path)), editor_in,
                                        handle_file(pose) if isinstance(pose, str) else pose,
                                        self.steps, self.guidance, request.seed, 1, self.resolution,
                                        api_name="/process")
            except EngineError:
                raise
            except Exception as exc:
                msg = str(exc) or exc.__class__.__name__
                retryable = any(h in msg.lower() for h in _QUOTA_HINTS)
                raise EngineError(f"FitDiT Space error: {msg}", retryable=retryable) from exc

            path = _first_image(result)
            if not path:
                raise EngineError("FitDiT returned no image", retryable=True)
            with Image.open(path) as out:
                out.load()
                image = out.convert("RGB").resize((WIDTH, HEIGHT), Image.LANCZOS)

        return TryOnOutput(
            image=image,
            mask_preview=None,
            metadata={"engine": "fitdit_space", "space": self.space_id, "category": category},
            # The area FitDiT repainted (its own or ours); the rest is the shopper's photo.
            mask=mask,
        )


def _first_image(result) -> str | None:
    """The gallery comes back as [{'image': path, 'caption': ...}, ...] (or plain paths)."""
    item = result[0] if isinstance(result, (list, tuple)) and result else result
    if isinstance(item, (list, tuple)) and item:
        item = item[0]
    if isinstance(item, dict):
        item = item.get("image") or item.get("path")
        if isinstance(item, dict):
            item = item.get("path")
    return item if isinstance(item, str) else None
