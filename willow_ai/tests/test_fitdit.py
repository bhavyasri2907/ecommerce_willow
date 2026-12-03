"""FitDiT Space engine against a fake Gradio client (no network, no GPU quota)."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from app.engines.base import EngineError, GarmentCategory, TryOnInput
from app.engines.fitdit_space import FitDiTSpaceEngine, _first_image


class FakeClient:
    """Mimics the Space: /generate_mask paints the top half, /process returns a red image."""

    def __init__(self, tmp: Path, fail: Exception | None = None):
        self.tmp, self.fail, self.calls = tmp, fail, []

    def predict(self, *args, api_name):
        self.calls.append((api_name, args))
        if self.fail:
            raise self.fail
        if api_name == "/generate_mask":
            layer = Image.new("RGBA", (768, 1024), (255, 255, 255, 0))
            ImageDraw.Draw(layer).rectangle((0, 0, 767, 500), fill=(255, 255, 255, 255))
            path = self.tmp / "space_layer.webp"
            layer.save(path)
            pose = self.tmp / "pose.png"
            Image.new("RGB", (768, 1024)).save(pose)
            return {"background": "bg", "layers": [str(path)], "composite": "c", "id": None}, str(pose)
        out = self.tmp / "out.webp"
        Image.new("RGB", (768, 1024), (200, 30, 30)).save(out)
        return [{"image": str(out), "caption": None}]


def run(tmp_path, category, mask=None, fail=None):
    engine = FitDiTSpaceEngine()
    client = FakeClient(tmp_path, fail)
    engine._client = client
    req = TryOnInput(person=Image.new("RGB", (900, 1200)), garment=Image.new("RGB", (600, 800)),
                     garment_description="top", category=category, mask=mask)
    return engine.generate(req), client


def test_top_uses_fitdits_own_area(tmp_path):
    out, client = run(tmp_path, GarmentCategory.UPPER_BODY)
    assert client.calls[0][0] == "/generate_mask" and client.calls[0][1][1] == "Upper-body"
    assert out.image.size == (768, 1024)
    assert out.mask.getpixel((384, 100)) == 255 and out.mask.getpixel((384, 900)) == 0
    assert out.metadata["category"] == "Upper-body"


def test_our_drawn_area_replaces_fitdits_for_bottoms(tmp_path):
    ours = Image.new("L", (768, 1024), 0)
    ImageDraw.Draw(ours).rectangle((0, 520, 767, 1023), fill=255)
    out, client = run(tmp_path, GarmentCategory.LOWER_BODY, mask=ours)
    assert client.calls[0][1][1] == "Lower-body"
    assert out.mask.getpixel((384, 900)) == 255 and out.mask.getpixel((384, 100)) == 0


def test_long_upper_garment_is_sent_as_a_dress(tmp_path):
    out, client = run(tmp_path, GarmentCategory.UPPER_BODY, mask=Image.new("L", (768, 1024), 255))
    assert client.calls[0][1][1] == "Dresses"


def test_quota_errors_are_retryable(tmp_path):
    with pytest.raises(EngineError) as err:
        run(tmp_path, GarmentCategory.UPPER_BODY, fail=RuntimeError("You have exceeded your ZeroGPU quota"))
    assert err.value.retryable


def test_first_image_shapes():
    assert _first_image([{"image": "a.png", "caption": None}]) == "a.png"
    assert _first_image(["b.png"]) == "b.png"
    assert _first_image([[{"image": {"path": "c.png"}}]]) == "c.png"
    assert _first_image([]) is None


def test_a_cancelled_connection_is_retried_once(tmp_path, monkeypatch):
    import app.engines.fitdit_space as mod
    monkeypatch.setattr(mod, "RETRY_WAIT_SECONDS", 0)

    class FlakyOnce(FakeClient):
        def __init__(self, tmp):
            super().__init__(tmp)
            self.failed = False

        def predict(self, *args, api_name):
            if api_name == "/process" and not self.failed:
                self.failed = True
                raise RuntimeError("CancelledError")
            return super().predict(*args, api_name=api_name)

    engine = FitDiTSpaceEngine()
    flaky = FlakyOnce(tmp_path)
    engine._client = flaky
    engine._get_client = lambda: flaky  # keep the same fake across the reconnect
    req = TryOnInput(person=Image.new("RGB", (900, 1200)), garment=Image.new("RGB", (600, 800)),
                     garment_description="jeans", category=GarmentCategory.UPPER_BODY)
    out = engine.generate(req)
    assert out.image.size == (768, 1024) and flaky.failed


def test_used_up_quota_is_not_retried(tmp_path, monkeypatch):
    import app.engines.fitdit_space as mod
    monkeypatch.setattr(mod, "RETRY_WAIT_SECONDS", 0)
    with pytest.raises(EngineError) as err:
        run(tmp_path, GarmentCategory.UPPER_BODY, fail=RuntimeError("You have exceeded your ZeroGPU quota"))
    assert err.value.retryable
