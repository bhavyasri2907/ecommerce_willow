"""Stores generated images on disk with a retention window.

Uploaded person photos are never written to disk by this service; only the
generated result (and the mask preview) are kept, for RESULT_TTL_HOURS.
Swap this class for S3/GCS storage later without touching the API.
"""

from __future__ import annotations

import re
import time
from pathlib import Path

from PIL import Image

_SAFE_NAME = re.compile(r"^[a-f0-9]{32}(_mask)?\.png$")


class ResultStorage:
    def __init__(self, root: Path, public_base_url: str, ttl_hours: int):
        self.root = root
        self.public_base_url = public_base_url.rstrip("/")
        self.ttl_seconds = ttl_hours * 3600
        self.root.mkdir(parents=True, exist_ok=True)

    def save(self, result_id: str, image: Image.Image, mask: Image.Image | None) -> dict:
        image.save(self.root / f"{result_id}.png")
        urls = {"result_url": self.url_for(f"{result_id}.png"), "mask_url": None}
        if mask is not None:
            mask.save(self.root / f"{result_id}_mask.png")
            urls["mask_url"] = self.url_for(f"{result_id}_mask.png")
        return urls

    def url_for(self, filename: str) -> str:
        return f"{self.public_base_url}/api/v1/tryon/results/{filename}"

    def path_for(self, filename: str) -> Path | None:
        if not _SAFE_NAME.match(filename):
            return None
        path = self.root / filename
        return path if path.is_file() else None

    def purge_expired(self) -> int:
        cutoff = time.time() - self.ttl_seconds
        removed = 0
        for f in self.root.glob("*.png"):
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
                    removed += 1
            except OSError:
                pass
        return removed
