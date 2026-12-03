"""Maps Willow product data to IDM-VTON inputs."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.engines.base import GarmentCategory
from app.services.catalog import WillowProduct

# The backend says per product (from its subcategory) which body region try-on replaces:
# UPPER, LOWER, or nothing (can't be tried on). These are the model's two mask families.
REGION_TO_CATEGORY: dict[str, GarmentCategory] = {
    "UPPER": GarmentCategory.UPPER_BODY,
    "LOWER": GarmentCategory.LOWER_BODY,
}
CATEGORY_TO_REGION = {c: r for r, c in REGION_TO_CATEGORY.items()}


def category_for_product(product: WillowProduct) -> GarmentCategory | None:
    """Try-on region from the product's subcategory (a saree or innerwear can't be tried
    on even though it's clothing); None = not available for this product."""
    return REGION_TO_CATEGORY.get((product.try_on_region or "").upper())


# Shape words worth putting in the prompt: without them the model guesses sleeve
# length, neckline and fit, which is how a cropped tee turns into a long shirt.
# Order matters: the first match in each group wins, so specific phrases come first.
_TRAITS: dict[GarmentCategory, tuple[tuple[tuple[str, ...], str], ...]] = {
    GarmentCategory.UPPER_BODY: (
        (("sleeveless", "sleeve less", "sleevless", "sleevs less", "sleeves less", "tank", "strappy", "spaghetti"),
         "sleeveless"),
        (("3/4 sleeve", "three-quarter sleeve", "three quarter sleeve"), "three-quarter sleeves"),
        (("short sleeve", "short-sleeve", "half sleeve", "half-sleeve", "t-shirt", "tee"), "short sleeves"),
        (("long sleeve", "long-sleeve", "full sleeve", "full-sleeve"), "long sleeves"),
    ),
    GarmentCategory.LOWER_BODY: (
        (("wide leg", "wide-leg", "palazzo"), "wide-leg"),
        (("skinny",), "skinny"),
        (("bootcut", "boot-cut", "flared", "flare"), "flared"),
        (("straight leg", "straight-leg", "straight fit"), "straight-leg"),
        (("jogger",), "jogger"),
        (("cargo",), "cargo"),
    ),
}
_NECKLINES = (
    (("v-neck", "v neck"), "v-neck"),
    (("turtleneck", "turtle neck", "high neck", "mock neck"), "high neck"),
    (("off-shoulder", "off shoulder", "half shoulder", "half shoulders", "bardot"), "off-shoulder"),
    (("square neck",), "square neck"),
    (("halter",), "halter neck"),
    (("polo",), "polo collar"),
    (("collar", "button-down", "button down"), "collared"),
    (("crew neck", "crew-neck", "round neck", "round-neck"), "crew neck"),
)
_FITS = (
    (("cropped", "crop"), "cropped"),
    (("oversized", "oversize", "boxy"), "oversized"),
    (("slim fit", "slim-fit", "fitted", "bodycon"), "fitted"),
    (("relaxed", "loose"), "relaxed fit"),
    (("high waist", "high-waist", "high rise", "high-rise"), "high-waisted"),
    (("longline", "tunic"), "longline"),
)


def _first(text: str, table) -> str | None:
    for words, label in table:
        if any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", text) for w in words):
            return label
    return None


def _garment_type(product: WillowProduct, category: GarmentCategory | None) -> str | None:
    """The subcategory as a noun for the prompt: "Off-Shoulder Tops" -> "off-shoulder top".
    Tops and dresses read better singular; bottoms ("jeans", "shorts") stay as they are."""
    label = (product.subcategory_label or "").strip().lower()
    if not label:
        return None
    if category is GarmentCategory.UPPER_BODY:
        head, _, last = label.rpartition(" ")
        if last.endswith("sses"):
            last = last[:-2]  # dresses -> dress
        elif last.endswith("s") and not last.endswith("ss"):
            last = last[:-1]  # tops -> top, kurtis -> kurti
        label = f"{head} {last}".strip()
    return label


def describe_garment(product: WillowProduct) -> str:
    """Garment caption used in IDM-VTON's prompts ("model is wearing <desc>" /
    "a photo of <desc>"): colour + material + the kind of garment (its subcategory, e.g.
    "off-shoulder top"), then the product name and shape details found in the name or
    description (sleeves, neckline, fit). Kept short like VITON-HD captions."""
    name = product.name.strip() or "garment"
    category = category_for_product(product)
    kind = _garment_type(product, category)

    parts: list[str] = []
    if product.color and product.color.lower() not in name.lower():
        parts.append(product.color.strip())
    if product.material and product.material.lower() not in name.lower():
        parts.append(product.material.strip())
    if kind and kind not in name.lower():
        # The garment's kind leads, the seller's name follows: "... off-shoulder top, zibra print".
        parts.append(kind)
        caption = " ".join(parts) + ", " + name
    else:
        caption = " ".join(parts + [name])

    # The name is the most reliable; the description often mentions other pieces
    # ("pair with wide-leg trousers"), so it only fills in what the name lacks.
    text = f" {name.lower()} {kind or ''} "
    full = f"{text} {(product.description or '').lower()} {(product.style or '').lower()} "
    traits: list[str] = []
    for table in (_TRAITS.get(category, ()), _NECKLINES if category is GarmentCategory.UPPER_BODY else (), _FITS):
        label = _first(text, table) or _first(full, table)
        if label and label not in caption.lower():
            traits.append(label)
    if traits:
        caption += ", " + ", ".join(traits)
    return caption[:120]


# --------------------------------------------------------------------------- length
# Garment lengths come from the backend's catalogue configuration (garment_lengths table,
# GET /api/catalog/config): label, where the hem sits on the body, flare, the words that
# mean that length, and the garment-photo shape that suggests it. Nothing is fixed here.


@dataclass(frozen=True)
class LengthSpec:
    code: str
    label: str
    # True: the model's automatic mask is right (it stops at the waistband).
    auto_mask: bool
    body_from: str | None = None  # "hip" | "knee" | "ankle"
    body_to: str | None = None
    fraction: float | None = None  # how far from body_from to body_to the hem sits
    flare: float | None = None  # hem width / hip width
    min_aspect: float | None = None  # garment photo height/width that suggests this length
    keywords: tuple[str, ...] = ()
    match_order: int = 0

    @property
    def needs_drawn_mask(self) -> bool:
        return not self.auto_mask

    @classmethod
    def from_api(cls, d: dict) -> "LengthSpec":
        num = lambda k: float(d[k]) if d.get(k) is not None else None  # noqa: E731
        return cls(
            code=str(d["code"]).upper(),
            label=d.get("label") or d["code"],
            auto_mask=bool(d.get("autoMask")),
            body_from=d.get("bodyFrom"),
            body_to=d.get("bodyTo"),
            fraction=num("fraction"),
            flare=num("flare"),
            min_aspect=num("minAspect"),
            keywords=tuple(k.lower() for k in d.get("keywords") or ()),
            match_order=int(d.get("matchOrder") or 0),
        )


@dataclass(frozen=True)
class LengthTable:
    specs: tuple[LengthSpec, ...] = field(default_factory=tuple)

    def get(self, code: str | None) -> LengthSpec | None:
        if not code:
            return None
        return next((s for s in self.specs if s.code == code.upper()), None)

    def from_text(self, product: WillowProduct) -> LengthSpec | None:
        """Length from words in the product's name, then its description."""
        ordered = sorted(self.specs, key=lambda s: s.match_order)
        for text in (product.name, product.description or ""):
            padded = f" {text.lower()} "
            for spec in ordered:
                if any(re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", padded) for w in spec.keywords):
                    return spec
        return None

    def longest(self) -> LengthSpec | None:
        """The length reaching furthest down the body (used for bottoms with no length set)."""
        order = {"hip": 0, "knee": 1, "ankle": 2}
        drawn = [s for s in self.specs if s.needs_drawn_mask and s.body_to in order and s.fraction is not None]
        return max(drawn, key=lambda s: (order[s.body_to], order.get(s.body_from, 0), s.fraction), default=None)

    def from_aspect(self, height_over_width: float | None) -> LengthSpec | None:
        """Rough guess from a cleaned, garment-only photo: long garments are tall and narrow.
        Picks the length with the highest min_aspect the photo reaches."""
        if height_over_width is None:
            return None
        reached = [s for s in self.specs if s.min_aspect is not None and height_over_width >= s.min_aspect]
        return max(reached, key=lambda s: s.min_aspect, default=None)
