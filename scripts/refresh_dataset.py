from __future__ import annotations

import argparse
import json
import os
import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

DATASET_FILES = [
    "country_pwe.json",
    "cities_pwe.json",
    "health_impact.json",
    "summary.json",
    "seasonal_trend.json",
]

BACKEND_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TARGET_DIR = BACKEND_ROOT / "app" / "dataset_cache"
DEFAULT_LOCAL_SOURCE = BACKEND_ROOT.parents[0] / "exposure-frontend" / "src" / "data" / "web_data"


def main() -> None:
    parser = argparse.ArgumentParser(description="Refresh the backend cached web_data JSON dataset.")
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=Path(os.environ.get("WEB_DATA_SOURCE_DIR", DEFAULT_LOCAL_SOURCE)),
        help="Local source directory containing the web_data JSON files.",
    )
    parser.add_argument(
        "--source-base-url",
        default=os.environ.get("WEB_DATA_SOURCE_BASE_URL"),
        help="Optional raw HTTP(S) base URL containing the web_data JSON files, such as a GitHub raw URL.",
    )
    parser.add_argument(
        "--target-dir",
        type=Path,
        default=DEFAULT_TARGET_DIR,
        help="Backend cache directory to update.",
    )
    args = parser.parse_args()

    args.target_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        for filename in DATASET_FILES:
            destination = temp_path / filename
            if args.source_base_url:
                fetch_url(args.source_base_url, filename, destination)
            else:
                source = args.source_dir / filename
                if not source.exists():
                    raise FileNotFoundError(f"Source dataset file not found: {source}")
                shutil.copyfile(source, destination)

            validate_json(destination)

        for filename in DATASET_FILES:
            shutil.copyfile(temp_path / filename, args.target_dir / filename)

    print(f"Refreshed {len(DATASET_FILES)} dataset file(s) in {args.target_dir}")


def fetch_url(base_url: str, filename: str, destination: Path) -> None:
    url = f"{base_url.rstrip('/')}/{filename}"
    with urlopen(url, timeout=30) as response:
        destination.write_bytes(response.read())


def validate_json(path: Path) -> None:
    with path.open("r", encoding="utf-8") as handle:
        json.load(handle)


if __name__ == "__main__":
    main()
