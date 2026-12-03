"""FASHN engine against a fake API (no network, no credits)."""

import json
from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.engines.base import EngineError, GarmentCategory, TryOnInput
from app.engines.fashn import FashnEngine, _fit


def png(size, colour=(10, 120, 200)):
    buf = BytesIO()
    Image.new("RGB", size, colour).save(buf, "PNG")
    return buf.getvalue()


def fake_api(states, output_size=(864, 1296), seen=None):
    """/run returns an id, /status walks through `states`, the CDN serves an image."""
    states = list(states)

    def handler(request: httpx.Request):
        if request.url.path == "/v1/run":
            if seen is not None:
                seen["body"] = json.loads(request.content)
                seen["auth"] = request.headers.get("authorization")
            return httpx.Response(200, json={"id": "pred-1", "error": None})
        if request.url.path == "/v1/status/pred-1":
            state = states.pop(0)
            if state == "completed":
                return httpx.Response(200, json={"id": "pred-1", "status": "completed",
                                                 "output": ["https://cdn.fashn.ai/pred-1/output_0.png"]})
            if state == "failed":
                return httpx.Response(200, json={"id": "pred-1", "status": "failed",
                                                 "error": {"name": "PoseError", "message": "no pose"}})
            return httpx.Response(200, json={"id": "pred-1", "status": state})
        if request.url.host == "cdn.fashn.ai":
            if seen is not None:
                seen["cdn_auth"] = request.headers.get("authorization")
            return httpx.Response(200, content=png(output_size))
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def tryon_input(category=GarmentCategory.UPPER_BODY, mask=None):
    return TryOnInput(person=Image.new("RGB", (768, 1024)), garment=Image.new("RGB", (600, 800)),
                      garment_description="top", category=category, mask=mask)


def engine(transport):
    return FashnEngine("key-123", poll_seconds=0, timeout_seconds=5, transport=transport)


def test_runs_polls_and_returns_the_image_at_the_photo_size():
    seen = {}
    out = engine(fake_api(["starting", "processing", "completed"], seen=seen)).generate(tryon_input())
    assert out.image.size == (768, 1024)  # 2:3 result fitted back to 3:4 without stretching
    assert seen["auth"] == "Bearer key-123"
    assert seen["cdn_auth"] is None  # the API key never goes to the CDN
    inputs = seen["body"]["inputs"]
    assert seen["body"]["model_name"] == "tryon-v1.6"
    assert inputs["category"] == "tops"
    assert inputs["model_image"].startswith("data:image/jpeg;base64,")
    assert out.mask is None


def test_categories_for_bottoms_and_long_garments():
    seen = {}
    mask = Image.new("L", (768, 1024), 255)
    engine(fake_api(["completed"], seen=seen)).generate(tryon_input(GarmentCategory.LOWER_BODY, mask))
    assert seen["body"]["inputs"]["category"] == "bottoms"
    out = engine(fake_api(["completed"], seen=seen)).generate(tryon_input(GarmentCategory.UPPER_BODY, mask))
    assert seen["body"]["inputs"]["category"] == "one-pieces"
    assert out.mask is mask  # our drawn area still limits what changes


def test_failed_prediction_is_reported():
    with pytest.raises(EngineError, match="PoseError"):
        engine(fake_api(["processing", "failed"])).generate(tryon_input())


def test_missing_key_is_not_ready():
    assert not FashnEngine(None).is_ready()
    with pytest.raises(EngineError):
        FashnEngine(None).generate(tryon_input())


def test_fit_crops_instead_of_stretching():
    tall = Image.new("RGB", (864, 1296))
    assert _fit(tall, (768, 1024)).size == (768, 1024)
