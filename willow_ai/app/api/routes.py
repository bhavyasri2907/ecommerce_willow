from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse

from app.api.schemas import Capabilities, ErrorResponse, JobResponse, TryOnResult
from app.engines.base import GarmentCategory
from app.services.garments import REGION_TO_CATEGORY
from app.services.tryon_service import Job, TryOnParams, TryOnService

router = APIRouter(prefix="/api/v1/tryon", tags=["virtual try-on"])
health_router = APIRouter(tags=["health"])

ERRORS = {
    404: {"model": ErrorResponse},
    422: {"model": ErrorResponse},
    502: {"model": ErrorResponse},
    503: {"model": ErrorResponse},
}


def _service(request: Request) -> TryOnService:
    return request.app.state.tryon_service


async def _params(
    person_image: UploadFile,
    product_id: int | None,
    product_image_index: int | None,
    garment_image: UploadFile | None,
    category: GarmentCategory | None,
    garment_description: str | None,
    garment_length: str | None,
    denoise_steps: int | None,
    seed: int,
    auto_crop: bool,
    request: Request,
) -> TryOnParams:
    settings = request.app.state.settings
    return TryOnParams(
        person_bytes=await person_image.read(),
        product_id=product_id,
        product_image_index=product_image_index,
        garment_bytes=await garment_image.read() if garment_image else None,
        category=category,
        garment_description=garment_description or None,
        garment_length=garment_length,
        denoise_steps=denoise_steps or settings.default_denoise_steps,
        seed=seed,
        auto_crop=auto_crop,
    )


def _job_response(job: Job, request: Request) -> JobResponse:
    base = request.app.state.settings.public_base_url.rstrip("/")
    return JobResponse(
        job_id=job.id,
        status=job.status.value,
        product_id=job.product_id,
        category=job.category.value,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        status_url=f"{base}/api/v1/tryon/jobs/{job.id}",
        result=TryOnResult(**job.result) if job.result else None,
        error=job.error,
        retryable=job.retryable,
    )


# Shared multipart form fields for /jobs and the synchronous endpoint.
PersonImage = Annotated[UploadFile, File(description="Full-body photo of the user (JPEG/PNG/WEBP)")]
ProductId = Annotated[int | None, Form(description="Willow product id (garment is taken from the catalogue)")]
ProductImageIndex = Annotated[int | None, Form(description="Which product image to use (default: the try-on photo, else the cover)")]
GarmentImage = Annotated[UploadFile | None, File(description="Garment photo, instead of product_id")]
Category = Annotated[GarmentCategory | None, Form(description="Only used with garment_image")]
GarmentDescription = Annotated[str | None, Form(max_length=200, description="Override the garment caption")]
GarmentLengthField = Annotated[str | None, Form(max_length=10, description="Only used with garment_image: length code (see GET /api/catalog/config on the Willow backend)")]
DenoiseSteps = Annotated[int | None, Form(ge=1, le=50)]
Seed = Annotated[int, Form(ge=0, le=2**31 - 1)]
AutoCrop = Annotated[bool, Form(description="Centre-crop the person photo to 3:4 first")]


@router.get("/capabilities", response_model=Capabilities)
def capabilities(request: Request) -> Capabilities:
    svc = _service(request)
    caps = svc.engine.capabilities()
    allowed = svc.allowed_categories()
    return Capabilities(
        engine=caps.name,
        model=caps.model,
        ready=svc.engine.is_ready(),
        runs_on=caps.runs_on,
        output_resolution=caps.output_resolution,
        supported_categories=[c.value for c in caps.supported_categories],
        experimental_categories=[c.value for c in caps.experimental_categories],
        regions={r: c in allowed for r, c in REGION_TO_CATEGORY.items()},
        notes=list(caps.notes),
    )


@router.post(
    "/jobs",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
    responses=ERRORS,
    summary="Start a try-on job (recommended)",
)
async def create_job(
    request: Request,
    person_image: PersonImage,
    product_id: ProductId = None,
    product_image_index: ProductImageIndex = None,
    garment_image: GarmentImage = None,
    category: Category = None,
    garment_description: GarmentDescription = None,
    garment_length: GarmentLengthField = None,
    denoise_steps: DenoiseSteps = None,
    seed: Seed = 42,
    auto_crop: AutoCrop = False,
) -> JobResponse:
    params = await _params(person_image, product_id, product_image_index, garment_image,
                           category, garment_description, garment_length, denoise_steps, seed, auto_crop, request)
    svc = _service(request)
    prepared = await run_in_threadpool(svc.prepare, params)
    return _job_response(svc.submit(prepared), request)


@router.get("/jobs/{job_id}", response_model=JobResponse, responses=ERRORS, summary="Poll a try-on job")
def get_job(job_id: str, request: Request) -> JobResponse:
    job = _service(request).get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found or expired")
    return _job_response(job, request)


@router.post("", response_model=TryOnResult, responses=ERRORS, summary="Run a try-on and wait for it")
async def tryon_sync(
    request: Request,
    person_image: PersonImage,
    product_id: ProductId = None,
    product_image_index: ProductImageIndex = None,
    garment_image: GarmentImage = None,
    category: Category = None,
    garment_description: GarmentDescription = None,
    garment_length: GarmentLengthField = None,
    denoise_steps: DenoiseSteps = None,
    seed: Seed = 42,
    auto_crop: AutoCrop = False,
) -> TryOnResult:
    params = await _params(person_image, product_id, product_image_index, garment_image,
                           category, garment_description, garment_length, denoise_steps, seed, auto_crop, request)
    svc = _service(request)
    prepared = await run_in_threadpool(svc.prepare, params)
    return TryOnResult(**await run_in_threadpool(svc.run, prepared))


@router.get("/results/{filename}", responses={404: {"model": ErrorResponse}}, summary="Download a result image")
def get_result(filename: str, request: Request):
    path = _service(request).storage.path_for(filename)
    if path is None:
        raise HTTPException(status_code=404, detail="Result not found or expired")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@health_router.get("/health")
def health(request: Request) -> dict:
    svc = _service(request)
    return {"status": "ok", "engine": svc.engine.capabilities().name, "engine_ready": svc.engine.is_ready()}
