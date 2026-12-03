"""Long tops and frocks: length detection and the mask that reaches the hem."""

from PIL import Image

from app.services.body import (
    L_ANKLE, L_EAR, L_ELBOW, L_HIP, L_KNEE, L_SHOULDER, L_WRIST, MOUTH_L, MOUTH_R, NOSE,
    R_ANKLE, R_EAR, R_ELBOW, R_HIP, R_KNEE, R_SHOULDER, R_WRIST, Pose, long_garment_mask,
)
from app.services.catalog import WillowProduct
from tests.fixtures import LENGTHS


def product(name, description=None):
    return WillowProduct(1, name, "TOP", None, None, None, description, ())


def code(spec):
    return spec.code if spec else None


def test_length_from_product_text_uses_table_keywords_in_match_order():
    assert code(LENGTHS.from_text(product("Half shoulders long frock"))) == "ANKLE"
    assert code(LENGTHS.from_text(product("semi Traditional sleevs less top with side cut"))) == "THIGH"
    assert code(LENGTHS.from_text(product("Floral midi dress"))) == "CALF"
    assert code(LENGTHS.from_text(product("Cotton kurti"))) == "KNEE"
    assert code(LENGTHS.from_text(product("Ribbed crop top"))) == "WAIST"
    assert LENGTHS.from_text(product("Linen Shirt")) is None
    assert code(LENGTHS.from_text(product("Linen Shirt", "A breezy tunic for summer"))) == "THIGH"


def test_length_from_garment_photo_shape():
    assert LENGTHS.from_aspect(None) is None
    assert LENGTHS.from_aspect(1.1) is None  # a t-shirt
    assert code(LENGTHS.from_aspect(1.8)) == "THIGH"
    assert code(LENGTHS.from_aspect(3.0)) == "ANKLE"


# A person standing in a 768x1024 frame (pixel keypoints).
POINTS = {
    NOSE: (384, 120), L_EAR: (410, 110), R_EAR: (358, 110), MOUTH_L: (395, 140), MOUTH_R: (373, 140),
    L_SHOULDER: (470, 230), R_SHOULDER: (298, 230), L_ELBOW: (490, 380), R_ELBOW: (278, 380),
    L_WRIST: (495, 500), R_WRIST: (273, 500), L_HIP: (430, 500), R_HIP: (338, 500),
    L_KNEE: (425, 730), R_KNEE: (343, 730), L_ANKLE: (420, 950), R_ANKLE: (348, 950),
}
POSE = Pose(points=POINTS, visibility={i: 1.0 for i in POINTS})


def lowest_row(mask: Image.Image) -> int:
    return mask.getbbox()[3]


def test_mask_reaches_the_hem_and_keeps_head_and_hands():
    thigh = long_garment_mask((768, 1024), POSE, LENGTHS.get("THIGH"))
    ankle = long_garment_mask((768, 1024), POSE, LENGTHS.get("ANKLE"))
    assert 600 < lowest_row(thigh) < 640  # halfway between hips (500) and knees (730)
    assert lowest_row(ankle) > 930
    for m in (thigh, ankle):
        assert m.getpixel((384, 350)) == 255  # chest
        assert m.getpixel((384, 120)) == 0  # face
        assert m.getpixel((384, 190)) == 0  # neck
        assert m.getpixel((495, 540)) == 0  # hand
    assert thigh.getpixel((384, 800)) == 0  # below a thigh-length hem the pants stay
    assert ankle.getpixel((384, 800)) == 255


def test_mask_needs_a_long_length():
    assert long_garment_mask((768, 1024), POSE, LENGTHS.get("WAIST")) is None


def test_subcategory_decides_try_on_region():
    from app.services.garments import category_for_product
    from app.engines.base import GarmentCategory
    saree = WillowProduct(1, "Silk saree", "DRESS", None, None, None, None, (), try_on_region=None)
    maxi = WillowProduct(2, "Floral dress", "DRESS", None, None, None, None, (),
                         try_on_region="UPPER", try_on_default_length="ANKLE")
    jeans = WillowProduct(3, "Jeans", "PANTS", None, None, None, None, (), try_on_region="LOWER")
    assert category_for_product(saree) is None
    assert category_for_product(maxi) is GarmentCategory.UPPER_BODY
    assert category_for_product(jeans) is GarmentCategory.LOWER_BODY


def test_a_new_length_added_in_the_database_just_works():
    from app.services.garments import LengthSpec, LengthTable
    table = LengthTable(LENGTHS.specs + (LengthSpec.from_api(
        {"code": "FLOOR", "label": "Floor", "bodyFrom": "ankle", "bodyTo": "ankle", "fraction": 0,
         "flare": 2.2, "matchOrder": 0, "keywords": ["floor sweeping"]}),))
    assert code(table.from_text(product("Floor sweeping gown"))) == "FLOOR"
    mask = long_garment_mask((768, 1024), POSE, table.get("FLOOR"))
    assert lowest_row(mask) > 940


# ------------------------------------------------------------------ bottoms

from app.services.body import lower_garment_mask  # noqa: E402


def test_pants_mask_covers_both_legs_to_the_shoes_and_keeps_the_top():
    m = lower_garment_mask((768, 1024), POSE, LENGTHS.get("ANKLE"), "LEGS")
    assert m.getpixel((425, 800)) == 255 and m.getpixel((345, 800)) == 255  # each leg
    assert m.getpixel((384, 470)) == 255  # waistband
    assert m.getpixel((384, 300)) == 0  # chest: the top stays
    assert m.getpixel((384, 120)) == 0  # face
    assert lowest_row(m) > 960  # past the ankle joint, down to the shoes


def test_shorts_and_skirts_stop_at_their_hem():
    shorts = lower_garment_mask((768, 1024), POSE, LENGTHS.get("THIGH"), "LEGS")
    assert 600 < lowest_row(shorts) < 640
    assert shorts.getpixel((425, 800)) == 0  # below the shorts the legs stay
    skirt = lower_garment_mask((768, 1024), POSE, LENGTHS.get("CALF"), "SKIRT")
    assert skirt.getpixel((384, 700)) == 255  # one panel, between the legs too
    assert 820 < lowest_row(skirt) < 880


def test_longest_length_for_bottoms_without_one():
    assert LENGTHS.longest().code == "ANKLE"
