"""API plumbing tests. The engine here is a test double that records its input;
it exists only to test request handling and is never used by the service."""

import time
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.engines.base import (
    EngineCapabilities,
    EngineError,
    GarmentCategory,
    TryOnEngine,
    TryOnOutput,
)
from app.main import create_app
from app.services.catalog import WillowProduct
from app.services.garments import describe_garment
from tests.fixtures import LENGTHS


class RecordingEngine(TryOnEngine):
    def __init__(self, fail: EngineError | None = None):
        self.calls = []
        self.fail = fail

    def capabilities(self):
        return EngineCapabilities(
            name="test", model="test", supported_categories=(GarmentCategory.UPPER_BODY,),
            experimental_categories=(), output_resolution=(768, 1024), runs_on="test",
        )

    def generate(self, request):
        self.calls.append(request)
        if self.fail:
            raise self.fail
        return TryOnOutput(image=request.person.copy(), mask_preview=None)


class FakeCatalog:
    products = {
        1: WillowProduct(1, "Linen Shirt", "TOP", "white", "linen", None, None, ("http://x/1.jpg",),
                         try_on_region="UPPER"),
        2: WillowProduct(2, "Jeans", "PANTS", "blue", "denim", None, None, ("http://x/2.jpg",),
                         try_on_region="LOWER"),
        3: WillowProduct(3, "Sneaker", "SHOES", "red", None, None, None, ("http://x/3.jpg",)),
    }

    def get_product(self, pid):
        from app.services.catalog import CatalogError
        if pid not in self.products:
            raise CatalogError("not found", status_code=404)
        return self.products[pid]

    def download_image(self, url):
        return Image.new("RGB", (600, 800), (200, 30, 30))

    def get_lengths(self):
        return LENGTHS


def png(w=600, h=900) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (w, h), (120, 120, 120)).save(buf, "PNG")
    return buf.getvalue()


@pytest.fixture
def make_client(tmp_path):
    def _make(engine=None):
        engine = engine or RecordingEngine()
        app = create_app(Settings(output_dir=tmp_path, _env_file=None), engine=engine)
        client = TestClient(app)
        client.__enter__()
        app.state.tryon_service.catalog = FakeCatalog()
        return client, engine
    return _make


def test_capabilities_lists_tryable_regions(make_client):
    client, _ = make_client()
    body = client.get("/api/v1/tryon/capabilities").json()
    assert body["regions"] == {"UPPER": True, "LOWER": False}


def test_sync_tryon_with_product(make_client):
    client, engine = make_client()
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png())}, data={"product_id": 1})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["category"] == "upper_body"
    assert body["garment_description"] == "white Linen Shirt"
    assert client.get(body["result_url"].replace("http://localhost:8000", "")).status_code == 200
    assert engine.calls[0].garment.size == (600, 800)


def test_job_flow(make_client):
    client, _ = make_client()
    r = client.post("/api/v1/tryon/jobs", files={"person_image": ("p.png", png())}, data={"product_id": 1})
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    for _ in range(50):
        body = client.get(f"/api/v1/tryon/jobs/{job_id}").json()
        if body["status"] in ("succeeded", "failed"):
            break
        time.sleep(0.05)
    assert body["status"] == "succeeded"
    assert body["result"]["id"] == job_id


def test_failed_job_reports_retryable(make_client):
    client, _ = make_client(RecordingEngine(fail=EngineError("quota exceeded", retryable=True)))
    job_id = client.post("/api/v1/tryon/jobs", files={"person_image": ("p.png", png())},
                         data={"product_id": 1}).json()["job_id"]
    for _ in range(50):
        body = client.get(f"/api/v1/tryon/jobs/{job_id}").json()
        if body["status"] != "queued" and body["status"] != "running":
            break
        time.sleep(0.05)
    assert body["status"] == "failed" and body["retryable"] is True


@pytest.mark.parametrize("pid,msg", [(2, "lower_body"), (3, "not available")])
def test_unsupported_products_rejected(make_client, pid, msg):
    client, engine = make_client()
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png())}, data={"product_id": pid})
    assert r.status_code == 422 and msg in r.json()["detail"]
    assert engine.calls == []


def test_unknown_product_404(make_client):
    client, _ = make_client()
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png())}, data={"product_id": 99})
    assert r.status_code == 404


def test_requires_exactly_one_garment_source(make_client):
    client, _ = make_client()
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png())})
    assert r.status_code == 422
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png()), "garment_image": ("g.png", png())},
                    data={"product_id": 1})
    assert r.status_code == 422


def test_rejects_tiny_and_non_image(make_client):
    client, _ = make_client()
    r = client.post("/api/v1/tryon", files={"person_image": ("p.png", png(100, 100))}, data={"product_id": 1})
    assert r.status_code == 422
    r = client.post("/api/v1/tryon", files={"person_image": ("p.txt", b"hello")}, data={"product_id": 1})
    assert r.status_code == 422


def test_result_path_traversal_blocked(make_client):
    client, _ = make_client()
    assert client.get("/api/v1/tryon/results/..%2F.env").status_code == 404


def test_describe_garment_skips_duplicate_material():
    p = WillowProduct(1, "Linen Shirt", "TOP", "white", "linen", None, None, (), try_on_region="UPPER")
    assert describe_garment(p) == "white Linen Shirt"
