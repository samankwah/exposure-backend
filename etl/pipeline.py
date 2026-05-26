from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.analytics import COUNTRIES, annual_metrics, hotspots, monthly_metrics


def build_fixture(country_id: str, year: int) -> dict:
    return {
        "metadata": {
            "source": "deterministic_sample",
            "countryId": country_id,
            "year": year,
            "adapters": ["sentinel5p_no2", "firms_fire", "worldpop_population"],
        },
        "countries": [country.__dict__ for country in COUNTRIES if country_id == "all" or country.id == country_id],
        "annual": annual_metrics(country_id, year),
        "monthly": monthly_metrics(country_id, year),
        "hotspots": hotspots(country_id),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build deterministic NO2 exposure fixtures.")
    parser.add_argument("--country-id", default="all")
    parser.add_argument("--year", default=2025, type=int)
    default_out = Path(__file__).resolve().parent / "out" / "sample_fixture.json"
    parser.add_argument("--out", default=str(default_out))
    args = parser.parse_args()

    target = Path(args.out)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build_fixture(args.country_id, args.year), indent=2), encoding="utf-8")
    print(f"Wrote {target}")


if __name__ == "__main__":
    main()
