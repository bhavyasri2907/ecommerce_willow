from __future__ import annotations

from pydantic import BaseModel


class TryOnResult(BaseModel):
    id: str
    result_url: str
    mask_url: str | None
    product_id: int | None
    category: str
    garment_description: str
    # Where the hem falls (WAIST = model's automatic mask) and how that was decided.
    garment_length: str = "AUTO"
    garment_length_source: str = "default"
    seed: int
    denoise_steps: int
    duration_seconds: float
    engine: dict


class JobResponse(BaseModel):
    job_id: str
    status: str
    product_id: int | None
    category: str
    created_at: float
    started_at: float | None = None
    finished_at: float | None = None
    status_url: str
    result: TryOnResult | None = None
    error: str | None = None
    retryable: bool = False


class Capabilities(BaseModel):
    engine: str
    model: str
    ready: bool
    runs_on: str
    output_resolution: tuple[int, int]
    supported_categories: list[str]
    experimental_categories: list[str]
    # Willow ProductType -> can it be tried on with the current engine?
    # Body region (UPPER, LOWER) -> whether this engine can try it on.
    regions: dict[str, bool]
    notes: list[str]


class ErrorResponse(BaseModel):
    detail: str
    retryable: bool = False
