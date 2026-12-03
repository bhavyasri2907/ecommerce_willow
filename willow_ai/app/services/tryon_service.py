"""Orchestrates a try-on: resolve garment -> validate -> run engine -> store."""

from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from enum import Enum

from app.engines.base import EngineError, GarmentCategory, TryOnEngine, TryOnInput
from app.services.catalog import WillowCatalogClient
from app.services.body import PoseDetector, long_garment_mask, lower_garment_mask
from app.services.garments import category_for_product, describe_garment
from app.services.images import (
    InvalidImageError,
    composite_onto_original,
    load_upload,
    normalise,
    pad_to_aspect,
    prepare_garment,
)
from app.services.storage import ResultStorage

log = logging.getLogger(__name__)


class TryOnValidationError(ValueError):
    """Bad request: unsupported product, bad image, missing garment, ..."""


@dataclass(frozen=True)
class TryOnParams:
    person_bytes: bytes
    product_id: int | None = None
    # None = the product's try-on photo if it has one, else its cover photo.
    product_image_index: int | None = None
    garment_bytes: bytes | None = None
    category: GarmentCategory | None = None
    garment_description: str | None = None
    # Only with garment_image: length code (garment_lengths) where its hem falls. Products carry their own.
    garment_length: str | None = None
    # Only with garment_image and category lower_body: "LEGS" or "SKIRT".
    lower_shape: str | None = None
    denoise_steps: int = 30
    seed: int = 42
    auto_crop: bool = False


@dataclass(frozen=True)
class PreparedTryOn:
    # input.person is the shopper's photo padded to 3:4 (never stretched).
    input: TryOnInput
    product_id: int | None
    # Where the shopper's own photo sits inside input.person; the result is cropped back to it.
    person_box: tuple[int, int, int, int] | None = None
    # Paste the original photo back outside the garment area (see composite_onto_original).
    keep_rest_of_photo: bool = True
    # Length code where the hem falls ("AUTO" = the model's own mask), and how that was decided.
    garment_length: str = "AUTO"
    length_source: str = "default"


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass
class Job:
    id: str
    product_id: int | None
    category: GarmentCategory
    status: JobStatus = JobStatus.QUEUED
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    finished_at: float | None = None
    result: dict | None = None
    error: str | None = None
    retryable: bool = False


class TryOnService:
    def __init__(
        self,
        engine: TryOnEngine,
        catalog: WillowCatalogClient,
        storage: ResultStorage,
        *,
        max_upload_bytes: int,
        max_concurrent_jobs: int,
        job_ttl_seconds: int,
        clean_garment_background: bool = True,
        keep_rest_of_photo: bool = True,
        pose_detector: PoseDetector | None = None,
    ):
        self.engine = engine
        self.catalog = catalog
        self.storage = storage
        self.max_upload_bytes = max_upload_bytes
        self.clean_garment_background = clean_garment_background
        self.keep_rest_of_photo = keep_rest_of_photo
        self.pose_detector = pose_detector
        self.job_ttl_seconds = job_ttl_seconds
        self._executor = ThreadPoolExecutor(
            max_workers=max_concurrent_jobs, thread_name_prefix="tryon"
        )
        self._jobs: dict[str, Job] = {}
        self._jobs_lock = threading.Lock()

    # --------------------------------------------------------------- prepare
    def allowed_categories(self) -> tuple[GarmentCategory, ...]:
        caps = self.engine.capabilities()
        return caps.supported_categories + caps.experimental_categories

    def prepare(self, p: TryOnParams) -> PreparedTryOn:
        if (p.product_id is None) == (p.garment_bytes is None):
            raise TryOnValidationError("Provide exactly one of product_id or garment_image")
        if not 1 <= p.denoise_steps <= 50:
            raise TryOnValidationError("denoise_steps must be between 1 and 50")

        try:
            person = load_upload(p.person_bytes, max_bytes=self.max_upload_bytes, label="person_image")
        except InvalidImageError as exc:
            raise TryOnValidationError(str(exc)) from exc

        if p.product_id is not None:
            product = self.catalog.get_product(p.product_id)
            category = category_for_product(product)
            if category is None:
                raise TryOnValidationError("Virtual try-on is not available for this product")
            if p.product_image_index is None:
                image_url = product.try_on_image or (product.images[0] if product.images else None)
                if image_url is None:
                    raise TryOnValidationError(f"Product {product.id} has no image")
            else:
                if not 0 <= p.product_image_index < len(product.images):
                    raise TryOnValidationError(
                        f"product_image_index must be between 0 and {max(len(product.images) - 1, 0)}"
                    )
                image_url = product.images[p.product_image_index]
            try:
                garment = normalise(self.catalog.download_image(image_url), label="product image")
            except InvalidImageError as exc:
                raise TryOnValidationError(str(exc)) from exc
            description = p.garment_description or describe_garment(product)
            lengths = self.catalog.get_lengths()
            length, length_source = lengths.get(product.try_on_length), "seller"
            if length is None:
                length, length_source = lengths.get(product.try_on_default_length), "subcategory"
            if length is None and category is GarmentCategory.UPPER_BODY:
                length, length_source = lengths.from_text(product), "product text"
            lower_shape = product.try_on_lower_shape
        else:
            try:
                garment = load_upload(p.garment_bytes, max_bytes=self.max_upload_bytes, label="garment_image")
            except InvalidImageError as exc:
                raise TryOnValidationError(str(exc)) from exc
            category = p.category or GarmentCategory.UPPER_BODY
            description = p.garment_description or "garment"
            lengths = self.catalog.get_lengths()
            length, length_source = lengths.get(p.garment_length), "request"
            if p.garment_length and length is None:
                raise TryOnValidationError(f"Unknown garment_length '{p.garment_length}'")
            lower_shape = p.lower_shape

        if category not in self.allowed_categories():
            caps = self.engine.capabilities()
            raise TryOnValidationError(
                f"'{category.value}' garments are not supported by the '{caps.name}' engine. "
                f"Supported: {', '.join(c.value for c in self.allowed_categories())}"
            )

        # The model works at 3:4; pad instead of letting it stretch either photo.
        garment, garment_ratio = prepare_garment(garment, remove_background=self.clean_garment_background)
        padded_person, person_box = pad_to_aspect(person)

        # Tops longer than the waist (kurtis, tunics, frocks): the model's automatic mask
        # stops at the waistband, so draw one down to the hem from body keypoints.
        if length is None and category is GarmentCategory.UPPER_BODY:
            length, length_source = lengths.from_aspect(garment_ratio), "garment photo"
        if length is None and category is GarmentCategory.LOWER_BODY:
            length, length_source = lengths.longest(), "default (full length)"
        if length is None:
            length_source = "default"
        mask = None
        if category is GarmentCategory.LOWER_BODY:
            # Bottoms always need a mask drawn from the legs' keypoints.
            pose = self.pose_detector.detect(padded_person) if self.pose_detector else None
            if pose is not None and length is not None:
                mask = lower_garment_mask(padded_person.size, pose, length, (lower_shape or "LEGS").upper(),
                                          padded_person)
            if mask is None:
                raise TryOnValidationError(
                    "We couldn't see your legs clearly. For bottoms, use a full-length photo "
                    "(head to feet), standing straight and facing the camera."
                )
        elif (category is GarmentCategory.UPPER_BODY and length is not None and length.needs_drawn_mask
                and self.pose_detector):
            pose = self.pose_detector.detect(padded_person)
            mask = long_garment_mask(padded_person.size, pose, length, padded_person) if pose else None
            if mask is None:
                log.warning("No usable body keypoints; %s-length garment falls back to the automatic mask",
                            length.code.lower())

        return PreparedTryOn(
            person_box=person_box,
            keep_rest_of_photo=self.keep_rest_of_photo,
            garment_length=length.code if length else "AUTO",
            length_source=length_source if mask is not None or length is None or not length.needs_drawn_mask
            else f"{length_source} (no body keypoints: automatic mask)",
            input=TryOnInput(
                person=padded_person,
                garment=garment,
                garment_description=description.strip(),
                category=category,
                denoise_steps=p.denoise_steps,
                seed=p.seed,
                auto_crop=p.auto_crop and mask is None,
                mask=mask,
            ),
            product_id=p.product_id,
        )

    # ------------------------------------------------------------------- run
    def run(self, prepared: PreparedTryOn, result_id: str | None = None) -> dict:
        result_id = result_id or uuid.uuid4().hex
        started = time.perf_counter()
        output = self.engine.generate(prepared.input)
        person = prepared.input.person
        if prepared.keep_rest_of_photo and output.mask is not None:
            # Only the garment area comes from the model; everything else (the other
            # garment, face, hands, background) is the shopper's own photo, pixel for pixel.
            image = composite_onto_original(person, output.image, output.mask)
        else:
            image = output.image.convert("RGB").resize(person.size)
        if prepared.person_box:
            image = image.crop(prepared.person_box)
        urls = self.storage.save(result_id, image, output.mask_preview)
        return {
            "id": result_id,
            **urls,
            "product_id": prepared.product_id,
            "category": prepared.input.category.value,
            "garment_description": prepared.input.garment_description,
            "garment_length": prepared.garment_length,
            "garment_length_source": prepared.length_source,
            "seed": prepared.input.seed,
            "denoise_steps": prepared.input.denoise_steps,
            "duration_seconds": round(time.perf_counter() - started, 2),
            "engine": output.metadata,
        }

    # ------------------------------------------------------------------ jobs
    def submit(self, prepared: PreparedTryOn) -> Job:
        self._purge_old_jobs()
        job = Job(id=uuid.uuid4().hex, product_id=prepared.product_id, category=prepared.input.category)
        with self._jobs_lock:
            self._jobs[job.id] = job
        self._executor.submit(self._execute, job, prepared)
        return job

    def get_job(self, job_id: str) -> Job | None:
        with self._jobs_lock:
            return self._jobs.get(job_id)

    def _execute(self, job: Job, prepared: PreparedTryOn) -> None:
        job.status = JobStatus.RUNNING
        job.started_at = time.time()
        try:
            job.result = self.run(prepared, result_id=job.id)
            job.status = JobStatus.SUCCEEDED
        except EngineError as exc:
            log.warning("Try-on job %s failed: %s", job.id, exc)
            job.error, job.retryable = str(exc), exc.retryable
            job.status = JobStatus.FAILED
        except Exception as exc:  # never let a worker thread die silently
            log.exception("Try-on job %s crashed", job.id)
            job.error = f"Internal error: {exc.__class__.__name__}"
            job.status = JobStatus.FAILED
        finally:
            job.finished_at = time.time()

    def _purge_old_jobs(self) -> None:
        cutoff = time.time() - self.job_ttl_seconds
        with self._jobs_lock:
            for jid in [j.id for j in self._jobs.values() if j.finished_at and j.finished_at < cutoff]:
                del self._jobs[jid]
        self.storage.purge_expired()

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
