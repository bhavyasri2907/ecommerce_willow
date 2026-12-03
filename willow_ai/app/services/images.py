"""Validation and normalisation of uploaded images."""

from __future__ import annotations

from io import BytesIO

import logging

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

log = logging.getLogger(__name__)

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_SIDE = 256
MAX_PIXELS = 40_000_000

# IDM-VTON works at 768x1024. Anything else gets stretched to that, which changes the
# shape and fit of the garment, so every image is padded to 3:4 first.
TRYON_ASPECT = 3 / 4
WHITE = (255, 255, 255)


class InvalidImageError(ValueError):
    pass


def load_upload(data: bytes, *, max_bytes: int, label: str) -> Image.Image:
    if not data:
        raise InvalidImageError(f"{label} is empty")
    if len(data) > max_bytes:
        raise InvalidImageError(f"{label} is larger than {max_bytes // (1024 * 1024)} MB")
    try:
        img = Image.open(BytesIO(data))
        fmt = img.format
        if img.width * img.height > MAX_PIXELS:
            raise InvalidImageError(f"{label} resolution is too large")
        img.load()
    except UnidentifiedImageError as exc:
        raise InvalidImageError(f"{label} is not a valid image") from exc
    if fmt not in ALLOWED_FORMATS:
        raise InvalidImageError(f"{label} must be JPEG, PNG or WEBP (got {fmt})")
    return normalise(img, label=label)


def normalise(img: Image.Image, *, label: str) -> Image.Image:
    # Phone photos carry rotation in EXIF; apply it so the body is upright.
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    if min(img.size) < MIN_SIDE:
        raise InvalidImageError(f"{label} must be at least {MIN_SIDE}px on its shortest side")
    return img


# --------------------------------------------------------------------------- try-on prep


def pad_to_aspect(
    img: Image.Image, aspect: float = TRYON_ASPECT, *, fill: tuple[int, int, int] | None = None, margin: float = 0.0
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Pads `img` (never crops or stretches it) to width/height == `aspect`.

    `margin` adds that fraction of the longer side as empty space all round.
    Returns the padded image and the box (left, top, right, bottom) where the
    original sits inside it, so a result can be cropped back later.
    `fill` defaults to the average colour of the image's border.
    """
    w, h = img.size
    pad = round(max(w, h) * margin)
    cw, ch = w + 2 * pad, h + 2 * pad
    if cw / ch < aspect:
        cw = round(ch * aspect)
    else:
        ch = round(cw / aspect)
    if (cw, ch) == (w, h):
        return img, (0, 0, w, h)
    canvas = Image.new("RGB", (cw, ch), fill or border_colour(img))
    left, top = (cw - w) // 2, (ch - h) // 2
    canvas.paste(img, (left, top))
    return canvas, (left, top, left + w, top + h)


def border_colour(img: Image.Image) -> tuple[int, int, int]:
    """Average colour of the outermost pixels."""
    w, h = img.size
    rgb = img.convert("RGB")
    strips = [rgb.crop((0, 0, w, 1)), rgb.crop((0, h - 1, w, h)), rgb.crop((0, 0, 1, h)), rgb.crop((w - 1, 0, w, h))]
    sums = [0.0, 0.0, 0.0]
    count = 0
    for s in strips:
        stat = ImageStat.Stat(s)
        n = s.width * s.height
        for i in range(3):
            sums[i] += stat.sum[i]
        count += n
    return tuple(int(v // count) for v in sums)  # type: ignore[return-value]


def _near_colour(img: Image.Image, colour: tuple[int, int, int], tolerance: int) -> Image.Image:
    """L mask: 255 where every channel is within `tolerance` of `colour`."""
    diff = ImageChops.difference(img, Image.new("RGB", img.size, colour))
    r, g, b = diff.split()
    worst = ImageChops.lighter(ImageChops.lighter(r, g), b)
    return worst.point(lambda v: 255 if v <= tolerance else 0)


def _plain_background_mask(img: Image.Image, tolerance: int = 28) -> Image.Image | None:
    """Foreground mask (255 = garment) for a product shot on a plain backdrop, or None
    when the backdrop isn't plain. Background = pixels close to the border colour AND
    connected to the border, so a white shirt on white keeps its inside."""
    work = img.copy()
    work.thumbnail((384, 384))
    colour = border_colour(work)
    near = _near_colour(work, colour, tolerance)

    w, h = work.size
    border = [near.getpixel((x, 0)) for x in range(w)] + [near.getpixel((x, h - 1)) for x in range(w)]
    border += [near.getpixel((0, y)) for y in range(h)] + [near.getpixel((w - 1, y)) for y in range(h)]
    if sum(1 for v in border if v) / len(border) < 0.85:
        return None  # busy background (lifestyle / model photo)

    # Flood the background from the border: 255 -> 128.
    for x, y in [(x, 0) for x in range(w)] + [(x, h - 1) for x in range(w)] + \
                [(0, y) for y in range(h)] + [(w - 1, y) for y in range(h)]:
        if near.getpixel((x, y)) == 255:
            ImageDraw.floodfill(near, (x, y), 128)
    fg = near.point(lambda v: 0 if v == 128 else 255)
    # Drop speckles, smooth the edge, back to full size.
    fg = fg.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    return fg.resize(img.size, Image.BILINEAR).point(lambda v: 255 if v >= 128 else 0)


def _rembg_mask(img: Image.Image) -> Image.Image | None:
    """Foreground mask from rembg, if it is installed (optional dependency)."""
    try:
        from rembg import remove  # type: ignore
    except ImportError:
        return None
    try:
        cut = remove(img)
    except Exception:  # pragma: no cover - model download / runtime problems
        log.warning("rembg failed; using the garment photo as it is", exc_info=True)
        return None
    return cut.split()[-1].point(lambda v: 255 if v >= 128 else 0)


def prepare_garment(img: Image.Image, *, remove_background: bool = True) -> tuple[Image.Image, float | None]:
    """Turns a product photo into what IDM-VTON was trained on: the garment alone,
    centred on white, 3:4, never stretched.

    Plain studio backdrops are removed with Pillow; other backgrounds only if the
    optional `rembg` package is installed. If neither applies the photo is just
    padded, so the garment shape is still preserved.

    Returns the image and, when the garment could be cut out, its height / width
    (a hint for how long it is), else None.
    """
    img = img.convert("RGB")
    if remove_background:
        fg = _plain_background_mask(img)
        if fg is None:
            fg = _rembg_mask(img)
        if fg is not None:
            share = sum(fg.histogram()[128:]) / (img.width * img.height)
            bbox = fg.getbbox()
            if bbox and 0.05 <= share <= 0.97:
                img = Image.composite(img, Image.new("RGB", img.size, WHITE), fg).crop(bbox)
                return pad_to_aspect(img, fill=WHITE, margin=0.06)[0], img.height / img.width
    return pad_to_aspect(img, fill=WHITE)[0], None


def mask_from_preview(preview: Image.Image) -> Image.Image:
    """IDM-VTON's "masked person" preview paints the area it regenerates flat grey
    (128,128,128). Recovers that area as an L mask (255 = regenerated)."""
    # A little tolerance: the Space may send the preview as lossy WebP.
    grey = _near_colour(preview.convert("RGB"), (128, 128, 128), 8)
    # Close small holes (person pixels that happen to be grey), then remove specks.
    grey = grey.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    return grey.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))


def composite_onto_original(
    original: Image.Image, generated: Image.Image, mask: Image.Image, *, grow: int = 9, feather: float = 3.0
) -> Image.Image:
    """Keeps every pixel of `original` outside the garment area and takes only the
    garment area from `generated`. This is what keeps the pants (when trying a top),
    the face, hands and background exactly as the shopper uploaded them.

    `mask` is 255 where the model was allowed to change the image. It is grown a
    little (so the new garment's edge isn't clipped) and feathered (no seam).
    """
    size = original.size
    generated = generated.convert("RGB").resize(size, Image.LANCZOS)
    mask = mask.convert("L").resize(size, Image.BILINEAR)
    if grow > 1:
        mask = mask.filter(ImageFilter.MaxFilter(grow if grow % 2 else grow + 1))
    if feather > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(feather))
    return Image.composite(generated, original.convert("RGB"), mask)
