"""Pre/post-processing that keeps try-ons faithful: no stretching, clean garment
photo, and nothing outside the garment area changes."""

from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.config import Settings
from app.engines.base import EngineCapabilities, GarmentCategory, TryOnEngine, TryOnOutput
from app.main import create_app
from app.services.catalog import WillowProduct
from app.services.garments import describe_garment
from tests.fixtures import LENGTHS
from app.services.images import (
    composite_onto_original,
    mask_from_preview,
    pad_to_aspect,
    prepare_garment,
)

RED, BLUE, GREEN, WHITE = (200, 30, 30), (20, 40, 200), (30, 160, 60), (255, 255, 255)


def test_pad_to_aspect_never_stretches():
    img = Image.new("RGB", (1000, 1000), BLUE)
    padded, box = pad_to_aspect(img)
    assert padded.size == (1000, 1333)
    assert padded.crop(box).tobytes() == img.tobytes()
    tall = Image.new("RGB", (300, 900), BLUE)
    padded, box = pad_to_aspect(tall)
    assert padded.size == (675, 900) and box == (187, 0, 487, 900)


def test_prepare_garment_crops_plain_background_and_centres():
    photo = Image.new("RGB", (1200, 800), (240, 240, 240))  # light grey studio backdrop
    ImageDraw.Draw(photo).rectangle((500, 200, 700, 600), fill=RED)
    out, _ = prepare_garment(photo)
    w, h = out.size
    assert abs(w / h - 3 / 4) < 0.01
    assert out.getpixel((0, 0)) == WHITE  # backdrop replaced by white
    assert out.getpixel((w // 2, h // 2)) == RED  # garment centred
    # The garment now fills most of the frame instead of a small patch of a wide photo.
    red_mask = Image.eval(out.convert("L"), lambda v: 255 if v == out.convert("L").getpixel((w // 2, h // 2)) else 0)
    assert sum(red_mask.histogram()[255:]) / (w * h) > 0.4


def test_prepare_garment_keeps_white_shirt_on_white():
    photo = Image.new("RGB", (600, 800), WHITE)
    draw = ImageDraw.Draw(photo)
    draw.rectangle((150, 150, 450, 650), outline=(60, 60, 60), width=6, fill=WHITE)
    out, _ = prepare_garment(photo)
    # The inside of the shirt is enclosed by its outline, so it isn't treated as backdrop
    # (it stays white either way, but the crop keeps the whole shirt).
    assert out.size[1] < 800 and out.size[1] > 500


def test_prepare_garment_leaves_busy_photo_alone_but_pads():
    photo = Image.new("RGB", (900, 600))
    photo.putdata([((x * 7) % 256, (x * 13) % 256, (x * 3) % 256) for x in range(900 * 600)])
    out, _ = prepare_garment(photo)
    assert abs(out.size[0] / out.size[1] - 3 / 4) < 0.01


def test_composite_keeps_everything_outside_the_mask():
    original = Image.new("RGB", (300, 400), BLUE)
    generated = Image.new("RGB", (768, 1024), RED)
    mask = Image.new("L", (768, 1024), 0)
    ImageDraw.Draw(mask).rectangle((0, 0, 767, 500), fill=255)  # top half = garment
    out = composite_onto_original(original, generated, mask)
    assert out.size == original.size
    assert out.getpixel((150, 50)) == RED
    for y in range(220, 400, 20):  # well below the mask edge: the "pants" are untouched
        assert out.getpixel((150, y)) == BLUE


def test_mask_from_preview_finds_grey_area():
    preview = Image.new("RGB", (768, 1024), BLUE)
    ImageDraw.Draw(preview).rectangle((100, 100, 600, 500), fill=(128, 128, 128))
    m = mask_from_preview(preview)
    assert m.getpixel((300, 300)) == 255 and m.getpixel((300, 800)) == 0


def test_describe_garment_adds_shape_details():
    tee = WillowProduct(1, "Cropped Graphic Tee", "TOP", "black", "cotton", None,
                        "Boxy cotton tee. Pair it with wide-leg jeans.", (), try_on_region="UPPER")
    # "cropped" is already in the name, and the jeans in the description don't leak in.
    assert describe_garment(tee) == "black cotton Cropped Graphic Tee, short sleeves"
    shirt = WillowProduct(2, "Oxford Shirt", "TOP", "blue", None, None, "Full sleeve, button-down collar.", (), try_on_region="UPPER")
    assert describe_garment(shirt) == "blue Oxford Shirt, long sleeves, collared"
    jeans = WillowProduct(3, "Denim Jeans", "PANTS", "blue", "denim", None, "High-rise, wide leg.", (), try_on_region="LOWER")
    assert describe_garment(jeans) == "blue Denim Jeans, wide-leg, high-waisted"
    # "tee" inside another word is not a match.
    plain = WillowProduct(4, "Linen Shirt", "TOP", None, None, None, "Quality guaranteed.", (), try_on_region="UPPER")
    assert describe_garment(plain) == "Linen Shirt"


# ------------------------------------------------------------------ end to end


class MaskedEngine(TryOnEngine):
    """Test double: paints the whole frame red, says only the top half is garment."""

    def __init__(self):
        self.calls = []

    def capabilities(self):
        return EngineCapabilities(
            name="test", model="test", supported_categories=(GarmentCategory.UPPER_BODY,),
            experimental_categories=(), output_resolution=(768, 1024), runs_on="test",
        )

    def generate(self, request):
        self.calls.append(request)
        mask = Image.new("L", (768, 1024), 0)
        ImageDraw.Draw(mask).rectangle((0, 0, 767, 450), fill=255)
        return TryOnOutput(image=Image.new("RGB", (768, 1024), RED), mask=mask)


class Catalog:
    def __init__(self, try_on_image=None):
        self.downloaded = []
        self.product = WillowProduct(1, "Linen Shirt", "TOP", "white", "linen", None, None,
                                     ("http://x/cover.jpg",), try_on_image, try_on_region="UPPER")

    def get_product(self, pid):
        return self.product

    def download_image(self, url):
        self.downloaded.append(url)
        return Image.new("RGB", (600, 800), RED)

    def get_lengths(self):
        return LENGTHS


def _client(tmp_path, engine, catalog):
    app = create_app(Settings(output_dir=tmp_path, _env_file=None), engine=engine)
    client = TestClient(app)
    client.__enter__()
    app.state.tryon_service.catalog = catalog
    return client


def _photo(w, h):
    img = Image.new("RGB", (w, h), BLUE)
    ImageDraw.Draw(img).rectangle((0, h // 2, w, h), fill=GREEN)  # the shopper's "pants"
    buf = BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_result_keeps_pants_and_original_size(tmp_path):
    engine = MaskedEngine()
    client = _client(tmp_path, engine, Catalog())
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", _photo(900, 900))}, data={"product_id": 1})
    assert r.status_code == 200, r.text
    # The engine got a 3:4 photo, not a stretched one.
    w, h = engine.calls[0].person.size
    assert abs(w / h - 3 / 4) < 0.01
    result = Image.open(BytesIO(client.get(r.json()["result_url"].replace("http://localhost:8000", "")).content))
    assert result.size == (900, 900)
    assert result.convert("RGB").getpixel((450, 850)) == GREEN  # pants untouched
    assert result.convert("RGB").getpixel((450, 100)) == RED  # top replaced


def test_try_on_photo_is_preferred_over_cover(tmp_path):
    catalog = Catalog(try_on_image="http://x/flatlay.png")
    client = _client(tmp_path, MaskedEngine(), catalog)
    client.post("/api/v1/tryon", files={"person_image": ("p.png", _photo(600, 800))}, data={"product_id": 1})
    assert catalog.downloaded == ["http://x/flatlay.png"]


def test_cover_used_without_try_on_photo(tmp_path):
    catalog = Catalog()
    client = _client(tmp_path, MaskedEngine(), catalog)
    client.post("/api/v1/tryon", files={"person_image": ("p.png", _photo(600, 800))}, data={"product_id": 1})
    assert catalog.downloaded == ["http://x/cover.jpg"]


class BottomsEngine(MaskedEngine):
    def capabilities(self):
        return EngineCapabilities(
            name="test", model="test",
            supported_categories=(GarmentCategory.UPPER_BODY, GarmentCategory.LOWER_BODY),
            experimental_categories=(), output_resolution=(768, 1024), runs_on="test",
        )


def test_bottoms_without_visible_legs_ask_for_a_full_length_photo(tmp_path):
    catalog = Catalog()
    catalog.product = WillowProduct(2, "Jeans", "PANTS", "blue", "denim", None, None,
                                    ("http://x/jeans.jpg",), try_on_region="LOWER",
                                    try_on_default_length="ANKLE", try_on_lower_shape="LEGS")
    engine = BottomsEngine()
    client = _client(tmp_path, engine, catalog)
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", _photo(600, 800))}, data={"product_id": 2})
    assert r.status_code == 422 and "full-length photo" in r.json()["detail"]
    assert engine.calls == []


def test_caption_names_the_kind_of_garment_from_the_subcategory():
    top = WillowProduct(1, "zibra print", "TOP", "brownish biege", "cotton", None, None, (),
                        try_on_region="UPPER", subcategory_label="Off-Shoulder Tops")
    assert describe_garment(top) == "brownish biege cotton off-shoulder top, zibra print"
    maxi = WillowProduct(2, "Floral Maxi Dress", "DRESS", "red", None, None, None, (),
                         try_on_region="UPPER", subcategory_label="Maxi Dresses")
    assert describe_garment(maxi).startswith("red maxi dress, Floral Maxi Dress") is False  # not repeated
    assert describe_garment(maxi) == "red Floral Maxi Dress"
    jeans = WillowProduct(3, "Trendy designer", "PANTS", "blue", None, None, None, (),
                          try_on_region="LOWER", subcategory_label="Jeans")
    assert describe_garment(jeans) == "blue jeans, Trendy designer"
