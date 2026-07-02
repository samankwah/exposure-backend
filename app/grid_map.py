from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from .dataset import DATASET_DIR
from .map_tiles import sanitize_path_part

NO2_GRID_ROOT = DATASET_DIR / "map_grid" / "no2"
NO2_GRID_METADATA = NO2_GRID_ROOT / "metadata.json"


@lru_cache(maxsize=1)
def no2_grid_metadata() -> dict[str, Any]:
    if not NO2_GRID_METADATA.exists():
        raise FileNotFoundError(f"NO2 grid metadata is unavailable: {NO2_GRID_METADATA}")

    with NO2_GRID_METADATA.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@lru_cache(maxsize=12)
def read_no2_grid(season: str, year: int) -> dict[str, Any]:
    grid_path = no2_grid_path(season, year)
    if not grid_path.exists() or not grid_path.is_file():
        raise HTTPException(status_code=404, detail="NO2 grid is unavailable")

    with grid_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def clear_no2_grid_cache() -> None:
    no2_grid_metadata.cache_clear()
    read_no2_grid.cache_clear()


def no2_grid_path(season: str, year: int) -> Path:
    safe_season = sanitize_path_part(season)
    return NO2_GRID_ROOT / safe_season / f"{year}.json"
