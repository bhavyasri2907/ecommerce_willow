"""A garment-length table shaped like the backend's (GET /api/catalog/config -> lengths),
with the same starting rows as willow_be's db/13_catalog_config.sql."""

from app.services.garments import LengthSpec, LengthTable

LENGTHS = LengthTable(tuple(LengthSpec.from_api(d) for d in [
    {"code": "WAIST", "label": "Waist", "autoMask": True, "matchOrder": 1,
     "keywords": ["crop", "cropped", "crop top", "bralette", "bustier"]},
    {"code": "HIP", "label": "Hip", "autoMask": False, "bodyFrom": "hip", "bodyTo": "knee",
     "fraction": 0.18, "flare": 1.15, "minAspect": 1.45, "matchOrder": 6, "keywords": ["hip length", "peplum"]},
    {"code": "THIGH", "label": "Mid-thigh", "autoMask": False, "bodyFrom": "hip", "bodyTo": "knee",
     "fraction": 0.55, "flare": 1.3, "minAspect": 1.7, "matchOrder": 4,
     "keywords": ["mini dress", "short kurti", "side cut", "side slit", "tunic", "longline"]},
    {"code": "KNEE", "label": "Knee", "autoMask": False, "bodyFrom": "knee", "bodyTo": "ankle",
     "fraction": 0.08, "flare": 1.6, "minAspect": 2.1, "matchOrder": 5, "keywords": ["frock", "dress", "kurta", "kurti"]},
    {"code": "CALF", "label": "Mid-calf", "autoMask": False, "bodyFrom": "knee", "bodyTo": "ankle",
     "fraction": 0.55, "flare": 1.8, "matchOrder": 3, "keywords": ["midi"]},
    {"code": "ANKLE", "label": "Ankle", "autoMask": False, "bodyFrom": "knee", "bodyTo": "ankle",
     "fraction": 0.97, "flare": 2.0, "minAspect": 2.6, "matchOrder": 2,
     "keywords": ["maxi", "gown", "anarkali", "long frock", "long dress"]},
]))
