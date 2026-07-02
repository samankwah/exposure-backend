from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from .dataset import DATASET_DIR

MAP_TILE_ROOT = DATASET_DIR / "map_tiles" / "no2"
MAP_TILE_METADATA = MAP_TILE_ROOT / "metadata.json"
MAP_TILE_MEDIA_TYPE = "application/vnd.mapbox-vector-tile"


@lru_cache(maxsize=1)
def map_tile_metadata() -> dict[str, Any]:
    if not MAP_TILE_METADATA.exists():
        raise FileNotFoundError(f"NO2 map tile metadata is unavailable: {MAP_TILE_METADATA}")

    with MAP_TILE_METADATA.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def clear_map_tile_cache() -> None:
    map_tile_metadata.cache_clear()


def read_map_tile(season: str, year: int, z: int, x: int, y: int) -> bytes | None:
    tile_path = map_tile_path(season, year, z, x, y)
    if not tile_path.exists() or not tile_path.is_file():
        return None
    return tile_path.read_bytes()


def map_tile_path(season: str, year: int, z: int, x: int, y: int) -> Path:
    safe_season = sanitize_path_part(season)
    return MAP_TILE_ROOT / safe_season / str(year) / str(z) / str(x) / f"{y}.mvt"


def sanitize_path_part(value: str) -> str:
    safe = "".join(character for character in value if character.isalnum() or character in {"-", "_"})
    if not safe or safe != value:
        raise HTTPException(status_code=404, detail="Invalid map tile path")
    return safe
