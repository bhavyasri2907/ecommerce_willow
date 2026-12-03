"""Service configuration, read from environment variables or willow_ai/.env."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

SERVICE_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SERVICE_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # Engine
    tryon_engine: Literal["fitdit_space", "hf_space", "local", "fashn"] = "fitdit_space"

    # hf_space engine
    hf_space_id: str = "yisol/IDM-VTON"
    hf_token: str | None = None
    hf_timeout_seconds: int = 600

    # fitdit_space engine (free, Hugging Face Space; uses HF_TOKEN too)
    fitdit_space_id: str = "BoyuanJiang/FitDiT"
    fitdit_steps: int = 20
    fitdit_guidance: float = 2.0
    fitdit_resolution: Literal["768x1024", "1152x1536", "1536x2048"] = "768x1024"

    # fashn engine (commercial API, paid per image): https://docs.fashn.ai
    fashn_api_key: str | None = None
    fashn_model: str = "tryon-v1.6"
    fashn_mode: Literal["performance", "balanced", "quality"] = "balanced"
    # auto | flat-lay | model (garment photos worn by a model)
    fashn_garment_photo_type: Literal["auto", "flat-lay", "model"] = "auto"
    fashn_timeout_seconds: int = 180

    # local engine
    idm_vton_repo: Path = SERVICE_ROOT / "third_party" / "IDM-VTON"
    idm_vton_weights: str = "yisol/IDM-VTON"
    local_device: str = "cuda:0"

    # Willow integration
    willow_api_base_url: str = "http://localhost:8080"
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://localhost:5174",
            "http://localhost:8080",
        ]
    )

    # Service
    public_base_url: str = "http://localhost:8000"
    output_dir: Path = SERVICE_ROOT / "outputs"
    result_ttl_hours: int = 24
    max_upload_mb: int = 10
    max_concurrent_jobs: int = 1
    default_denoise_steps: int = 30
    allow_experimental_categories: bool = False

    # Accuracy
    # Remove a plain backdrop from the garment photo and centre it on white
    # (other backdrops too if the optional `rembg` package is installed).
    clean_garment_background: bool = True
    # Only the garment area comes from the model; the rest of the result is the
    # shopper's own photo (their pants stay the same when trying a top, and so on).
    keep_rest_of_photo: bool = True
    # Long tops and frocks: body keypoints (MediaPipe Pose, CPU) to draw the mask down to
    # the hem. The model file is downloaded here on first use.
    long_garment_mask: bool = True
    pose_model_path: Path = SERVICE_ROOT / "models" / "pose_landmarker_full.task"

    @field_validator("hf_token", "fashn_api_key", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        return v or None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_csv(cls, v):
        if isinstance(v, str) and not v.strip().startswith("["):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("idm_vton_repo", "output_dir", "pose_model_path", mode="after")
    @classmethod
    def _resolve(cls, v: Path) -> Path:
        return v if v.is_absolute() else (SERVICE_ROOT / v).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
