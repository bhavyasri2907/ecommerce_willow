"""IDM-VTON via the official Hugging Face Space (yisol/IDM-VTON).

Real model output, no GPU required locally. Trade-offs:
  * requests queue on shared ZeroGPU hardware and are rate-limited per user/IP
    (set HF_TOKEN to use your own quota);
  * the person photo is uploaded to Hugging Face, so use it for development
    only, never for real customer photos;
  * the Space's auto-mask is hard-coded to "upper_body"; bottoms and long garments
    are sent with a mask drawn by this service instead.
"""

from __future__ import annotations

import logging
import tempfile
import threading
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
from app.services.images import mask_from_preview

log = logging.getLogger(__name__)

_QUOTA_HINTS = ("quota", "exceeded", "queue", "too many", "rate limit", "gpu", "timed out", "timeout", "connection",
                "cancel", "forcibly closed", "disconnect")


class HuggingFaceSpaceEngine(TryOnEngine):
    def __init__(self, space_id: str, token: str | None, timeout_seconds: int):
        self.space_id = space_id
        self.token = token
        self.timeout_seconds = timeout_seconds
        self._client = None
        self._lock = threading.Lock()

    def capabilities(self) -> EngineCapabilities:
        return EngineCapabilities(
            name="hf_space",
            model=f"IDM-VTON (Hugging Face Space {self.space_id})",
            # Lower body works with the mask this service draws from body keypoints.
            supported_categories=(GarmentCategory.UPPER_BODY, GarmentCategory.LOWER_BODY),
            experimental_categories=(),
            output_resolution=(768, 1024),
            runs_on="Hugging Face ZeroGPU (remote)",
            notes=(
                "Development use only: photos are uploaded to Hugging Face.",
                "Bottoms use a mask drawn from body keypoints and need a full-length photo.",
                "Shared queue; a request can take from ~30 s to several minutes.",
                "Licence: CC BY-NC-SA 4.0 (non-commercial).",
            ),
        )

    def _get_client(self):
        with self._lock:
            if self._client is None:
                try:
                    from gradio_client import Client
                except ImportError as exc:  # pragma: no cover
                    raise EngineError("gradio_client is not installed") from exc
                log.info("Connecting to Hugging Face Space %s", self.space_id)
                try:
                    import httpx

                    # gradio_client defaults every HTTP call to a 20 s timeout, which a busy or
                    # cold ZeroGPU Space regularly exceeds ("The read operation timed out").
                    self._client = Client(
                        self.space_id,
                        token=self.token,
                        verbose=False,
                        httpx_kwargs={
                            "timeout": httpx.Timeout(self.timeout_seconds, connect=30.0)
                        },
                    )
                except Exception as exc:
                    raise EngineError(
                        f"Could not reach Space {self.space_id}: {exc}", retryable=True
                    ) from exc
            return self._client

    def load(self) -> None:
        # Connect lazily on first request so the service starts even when offline.
        pass

    def is_ready(self) -> bool:
        return True

    def generate(self, request: TryOnInput) -> TryOnOutput:
        if request.category is not GarmentCategory.UPPER_BODY and request.mask is None:
            raise EngineError(
                "The IDM-VTON Space's automatic mask only covers upper-body garments; "
                "bottoms need a drawn mask."
            )

        from gradio_client import handle_file

        client = self._get_client()
        with tempfile.TemporaryDirectory(prefix="willow_tryon_") as tmp:
            person_path = Path(tmp) / "person.jpg"
            garment_path = Path(tmp) / "garment.jpg"
            request.person.save(person_path, quality=95)
            request.garment.save(garment_path, quality=95)
            layers = []
            if request.mask is not None:
                # The Space reads a drawn layer as the mask (any non-black pixel = inpaint).
                drawn_mask = Path(tmp) / "mask.png"
                request.mask.convert("L").resize(request.person.size).convert("RGB").save(drawn_mask)
                layers = [handle_file(str(drawn_mask))]

            try:
                job = client.submit(
                    {
                        "background": handle_file(str(person_path)),
                        "layers": layers,
                        "composite": None,
                    },
                    handle_file(str(garment_path)),
                    request.garment_description,
                    # is_checked: auto-generate the mask (OpenPose + human parsing), unless we drew one.
                    request.mask is None,
                    # The Space resizes a drawn mask to the full photo, so cropping would misalign it.
                    request.auto_crop and request.mask is None,
                    request.denoise_steps,
                    request.seed,
                    api_name="/tryon",
                )
                result_path, mask_path = job.result(timeout=self.timeout_seconds)
            except TimeoutError as exc:
                raise EngineError(
                    "The Hugging Face Space did not finish in time", retryable=True
                ) from exc
            except Exception as exc:
                msg = str(exc) or exc.__class__.__name__
                retryable = any(h in msg.lower() for h in _QUOTA_HINTS)
                raise EngineError(f"IDM-VTON Space error: {msg}", retryable=retryable) from exc

            image = _open(result_path)
            mask = _open(mask_path) if mask_path else None

        return TryOnOutput(
            image=image,
            mask_preview=mask,
            metadata={"engine": "hf_space", "space": self.space_id},
            # Our own mask when we drew one; otherwise the Space only returns the grey
            # "masked person" preview, so recover the area from it.
            mask=request.mask if request.mask is not None
            else (mask_from_preview(mask) if mask is not None else None),
        )


def _open(path: str) -> Image.Image:
    with Image.open(path) as img:
        img.load()
        return img.convert("RGB")
