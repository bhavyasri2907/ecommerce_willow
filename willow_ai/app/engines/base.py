"""The contract every try-on engine implements.

An engine takes a person photo + garment photo and returns a generated image.
Everything Willow-specific (products, storage, jobs) lives outside the engines,
so a new model (e.g. a future IDM-VTON release or another VTON model) only
needs a new subclass registered in engines/factory.py.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum

from PIL import Image


class GarmentCategory(str, Enum):
    """Garment regions IDM-VTON's masking code understands."""

    UPPER_BODY = "upper_body"
    LOWER_BODY = "lower_body"
    DRESSES = "dresses"


@dataclass(frozen=True)
class TryOnInput:
    person: Image.Image
    garment: Image.Image
    garment_description: str
    category: GarmentCategory = GarmentCategory.UPPER_BODY
    denoise_steps: int = 30
    seed: int = 42
    # Center-crop the person photo to 3:4 before inference (helps with wide photos).
    auto_crop: bool = False
    # L mask (same size as `person`, 255 = draw the garment here) to use instead of the
    # model's automatic one, e.g. reaching down to the hem of a long top or frock.
    mask: Image.Image | None = None


@dataclass
class TryOnOutput:
    image: Image.Image
    # The masked person image the model inpainted (useful for debugging).
    mask_preview: Image.Image | None = None
    metadata: dict = field(default_factory=dict)
    # L mask aligned with `image`, 255 where the model was meant to put the garment.
    # The service pastes the shopper's original photo back everywhere else, so
    # e.g. their pants stay untouched when they try on a top. None = keep `image` as is.
    mask: Image.Image | None = None


@dataclass(frozen=True)
class EngineCapabilities:
    name: str
    model: str
    supported_categories: tuple[GarmentCategory, ...]
    experimental_categories: tuple[GarmentCategory, ...]
    output_resolution: tuple[int, int]
    runs_on: str
    notes: tuple[str, ...] = ()


class EngineError(RuntimeError):
    """Raised when inference fails. `retryable` hints at queue/quota problems."""

    def __init__(self, message: str, *, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class TryOnEngine(ABC):
    @abstractmethod
    def capabilities(self) -> EngineCapabilities: ...

    def load(self) -> None:
        """Load models / open connections. Called once at startup."""

    def is_ready(self) -> bool:
        return True

    @abstractmethod
    def generate(self, request: TryOnInput) -> TryOnOutput:
        """Blocking inference call. Runs in a worker thread."""
