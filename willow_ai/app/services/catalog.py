"""Reads products from the existing Willow Spring Boot API (GET /api/products/{id}).

The AI service never touches PostgreSQL directly; the Spring Boot backend stays
the single owner of product data.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from io import BytesIO
from urllib.parse import urljoin

import httpx
from PIL import Image


log = logging.getLogger(__name__)


class CatalogError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class WillowProduct:
    id: int
    name: str
    type: str  # TOP | PANTS | SHOES | BAG | ACCESSORY
    color: str | None
    material: str | None
    style: str | None
    description: str | None
    images: tuple[str, ...]
    # The seller's dedicated try-on photo (garment alone, front, plain background), if any.
    try_on_image: str | None = None
    # Where the hem falls (WAIST, HIP, THIGH, KNEE, CALF, ANKLE) if the seller set it.
    try_on_length: str | None = None
    # From the backend's category tree: "UPPER", "LOWER" or None (can't be tried on),
    # and the subcategory's usual hem length code.
    try_on_region: str | None = None
    try_on_default_length: str | None = None
    # For LOWER try-on: "LEGS" (pants, shorts) or "SKIRT".
    try_on_lower_shape: str | None = None
    # The product's subcategory name from the category tree, e.g. "Off-Shoulder Tops".
    subcategory_label: str | None = None


class WillowCatalogClient:
    def __init__(self, base_url: str, timeout: float = 15.0, config_ttl_seconds: float = 60.0):
        self.base_url = base_url.rstrip("/") + "/"
        self.timeout = timeout
        self.config_ttl_seconds = config_ttl_seconds
        self._lengths = None
        self._lengths_at = 0.0
        self._lock = threading.Lock()

    def get_lengths(self):
        """Garment lengths from the backend's catalogue configuration (GET /api/catalog/config),
        re-read every `config_ttl_seconds`. If the backend can't be reached the last table is
        kept; with none at all an empty table is returned (long garments then use the model's
        automatic mask)."""
        from app.services.garments import LengthSpec, LengthTable

        with self._lock:
            if self._lengths is not None and time.monotonic() - self._lengths_at < self.config_ttl_seconds:
                return self._lengths
            try:
                resp = httpx.get(urljoin(self.base_url, "api/catalog/config"), timeout=self.timeout)
                resp.raise_for_status()
                self._lengths = LengthTable(tuple(LengthSpec.from_api(d) for d in resp.json().get("lengths") or ()))
            except (httpx.HTTPError, ValueError, KeyError) as exc:
                log.warning("Could not load garment lengths from %s: %s", self.base_url, exc)
                if self._lengths is None:
                    return LengthTable()
            self._lengths_at = time.monotonic()
            return self._lengths

    def get_product(self, product_id: int) -> WillowProduct:
        url = urljoin(self.base_url, f"api/products/{product_id}")
        try:
            resp = httpx.get(url, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise CatalogError(f"Willow backend unreachable at {self.base_url}: {exc}") from exc
        if resp.status_code == 404:
            raise CatalogError(f"Product {product_id} not found", status_code=404)
        if resp.status_code >= 400:
            raise CatalogError(f"Willow backend returned {resp.status_code} for product {product_id}")
        data = resp.json()
        images = tuple(data.get("images") or ([data["imageUrl"]] if data.get("imageUrl") else []))
        return WillowProduct(
            id=data["id"],
            name=data.get("name") or "",
            type=(data.get("type") or "").upper(),
            color=data.get("color"),
            material=data.get("material"),
            style=data.get("style"),
            description=data.get("description"),
            images=images,
            try_on_image=data.get("tryOnImageUrl") or None,
            try_on_length=data.get("tryOnLength") or None,
            try_on_region=data.get("tryOnRegion") or None,
            try_on_default_length=data.get("tryOnDefaultLength") or None,
            try_on_lower_shape=data.get("tryOnLowerShape") or None,
            subcategory_label=data.get("subcategoryLabel") or None,
        )

    def download_image(self, url: str) -> Image.Image:
        # Product image URLs are absolute (http://localhost:8080/uploads/...),
        # but accept relative ones too.
        full = url if url.startswith(("http://", "https://")) else urljoin(self.base_url, url.lstrip("/"))
        try:
            resp = httpx.get(full, timeout=self.timeout, follow_redirects=True)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise CatalogError(f"Could not download product image {full}: {exc}") from exc
        try:
            img = Image.open(BytesIO(resp.content))
            img.load()
        except Exception as exc:
            raise CatalogError(f"Product image {full} is not a valid image") from exc
        return img
