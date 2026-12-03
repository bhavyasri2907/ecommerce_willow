"""Build the engine selected by TRYON_ENGINE. Register new engines here."""

from app.config import Settings
from app.engines.base import TryOnEngine


def create_engine(settings: Settings) -> TryOnEngine:
    if settings.tryon_engine == "fitdit_space":
        from app.engines.fitdit_space import FitDiTSpaceEngine

        return FitDiTSpaceEngine(
            space_id=settings.fitdit_space_id,
            token=settings.hf_token,
            timeout_seconds=settings.hf_timeout_seconds,
            steps=settings.fitdit_steps,
            guidance=settings.fitdit_guidance,
            resolution=settings.fitdit_resolution,
        )
    if settings.tryon_engine == "hf_space":
        from app.engines.hf_space import HuggingFaceSpaceEngine

        return HuggingFaceSpaceEngine(
            space_id=settings.hf_space_id,
            token=settings.hf_token,
            timeout_seconds=settings.hf_timeout_seconds,
        )
    if settings.tryon_engine == "local":
        # Imported lazily: torch/diffusers are only needed for this engine.
        from app.engines.local_idm import LocalIDMVTONEngine

        return LocalIDMVTONEngine(
            repo=settings.idm_vton_repo,
            weights=settings.idm_vton_weights,
            device=settings.local_device,
            allow_experimental=settings.allow_experimental_categories,
        )
    if settings.tryon_engine == "fashn":
        from app.engines.fashn import FashnEngine

        return FashnEngine(
            api_key=settings.fashn_api_key,
            model_name=settings.fashn_model,
            mode=settings.fashn_mode,
            garment_photo_type=settings.fashn_garment_photo_type,
            timeout_seconds=settings.fashn_timeout_seconds,
        )
    raise ValueError(f"Unknown TRYON_ENGINE: {settings.tryon_engine}")
