"""Side-by-side comparison of try-on engines on real Willow products.

Runs the same shopper photo and products through each engine with the full pipeline (garment
cleanup, length/region from the catalogue, drawn masks, compositing) and saves one image per
product: shopper photo | garment | one column per engine.

    python -m scripts.compare_engines --photo me.jpg --products 1007 1004 1000
    python -m scripts.compare_engines --photo me.jpg --products 1007 --engines fashn

Needs the Willow backend running (WILLOW_API_BASE_URL). The fashn engine needs FASHN_API_KEY
in .env and costs credits (1 per image on tryon-v1.6). Results go to outputs/compare/.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from app.config import Settings
from app.engines.base import EngineError
from app.engines.factory import create_engine
from app.services.body import PoseDetector
from app.services.catalog import WillowCatalogClient
from app.services.storage import ResultStorage
from app.services.tryon_service import TryOnParams, TryOnService, TryOnValidationError

TILE = (420, 560)


def tile(img: Image.Image, label: str) -> Image.Image:
    out = Image.new("RGB", (TILE[0], TILE[1] + 34), "white")
    copy = img.convert("RGB")
    copy.thumbnail(TILE)
    out.paste(copy, ((TILE[0] - copy.width) // 2, (TILE[1] - copy.height) // 2))
    ImageDraw.Draw(out).text((10, TILE[1] + 10), label, fill=(44, 24, 30))
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photo", required=True, type=Path, help="shopper photo (full length for bottoms)")
    ap.add_argument("--products", required=True, nargs="+", type=int, help="Willow product ids")
    ap.add_argument("--engines", nargs="+", default=["fitdit_space", "hf_space"], choices=["fitdit_space", "hf_space", "fashn", "local"])
    args = ap.parse_args()

    base = Settings()
    out_dir = base.output_dir / "compare"
    out_dir.mkdir(parents=True, exist_ok=True)
    person_bytes = args.photo.read_bytes()
    catalog = WillowCatalogClient(base.willow_api_base_url)
    pose = PoseDetector(base.pose_model_path)

    services = {}
    for name in args.engines:
        settings = base.model_copy(update={"tryon_engine": name})
        engine = create_engine(settings)
        if not engine.is_ready() and name == "fashn":
            print(f"skipping {name}: FASHN_API_KEY is not set")
            continue
        services[name] = TryOnService(
            engine, catalog, ResultStorage(out_dir / name, base.public_base_url, 24),
            max_upload_bytes=base.max_upload_mb * 1024 * 1024, max_concurrent_jobs=1, job_ttl_seconds=3600,
            pose_detector=pose,
        )
    if not services:
        print("no engine available")
        return 1

    for pid in args.products:
        tiles = [tile(Image.open(args.photo), "your photo")]
        garment_done = False
        for name, svc in services.items():
            try:
                prepared = svc.prepare(TryOnParams(person_bytes=person_bytes, product_id=pid))
                if not garment_done:
                    tiles.append(tile(prepared.input.garment, f"garment: {prepared.input.garment_description[:48]}"))
                    garment_done = True
                started = time.perf_counter()
                result = svc.run(prepared)
                path = svc.storage.path_for(f"{result['id']}.png")
                tiles.append(tile(Image.open(path), f"{name} ({time.perf_counter() - started:.0f}s)"))
                print(f"product {pid} / {name}: ok, length {result['garment_length']}")
            except (EngineError, TryOnValidationError) as exc:
                print(f"product {pid} / {name}: failed: {exc}")
                tiles.append(tile(Image.new("RGB", TILE, (245, 235, 238)), f"{name}: failed"))
        sheet = Image.new("RGB", (TILE[0] * len(tiles), TILE[1] + 34), "white")
        for i, t in enumerate(tiles):
            sheet.paste(t, (i * TILE[0], 0))
        target = out_dir / f"product_{pid}.png"
        sheet.save(target)
        print(f"  -> {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
