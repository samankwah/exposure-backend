from __future__ import annotations

import os
from base64 import b64decode

from fastapi import FastAPI, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from .analytics import (
    COUNTRIES,
    CITIES,
    annual_metrics,
    country_ranking,
    dashboard_summary,
    hotspots,
    monthly_metrics,
)
from .dataset import (
    DATASET_FILES,
    adapted_dataset,
    city_rows,
    country_rows,
    health_impact,
    health_risk_tier_rows,
    raw_dataset,
    season_to_web_data,
    summary as dataset_summary,
)
from .grid_map import no2_grid_metadata, read_no2_grid
from .map_tiles import MAP_TILE_MEDIA_TYPE, map_tile_metadata, read_map_tile
from .schemas import (
    DatasetAdaptedResponse,
    MapGridMetadataResponse,
    MapTileMetadataResponse,
    ReportRequest,
    ReportResponse,
    SummaryResponse,
)

app = FastAPI(title="West Africa NO2 Exposure API", version="0.1.0")

MAP_METADATA_CACHE_CONTROL = "public, max-age=3600"
MAP_GRID_DATA_CACHE_CONTROL = "public, max-age=86400, immutable"
PRODUCTION_FRONTEND_ORIGIN = "https://no2exposure.netlify.app"
DEFAULT_FRONTEND_ALLOWED_ORIGINS = (
    PRODUCTION_FRONTEND_ORIGIN,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
FRONTEND_ALLOWED_ORIGINS_ENV = "FRONTEND_ALLOWED_ORIGINS"
FRONTEND_DEV_ORIGIN_REGEX = r"^http://(localhost|127\.0\.0\.1):30\d{2}$"


def parse_allowed_origins(value: str | None) -> list[str]:
    if value is None:
        return list(DEFAULT_FRONTEND_ALLOWED_ORIGINS)

    origins = [origin.strip().rstrip("/") for origin in value.split(",") if origin.strip()]
    return origins or list(DEFAULT_FRONTEND_ALLOWED_ORIGINS)


FRONTEND_ALLOWED_ORIGINS = parse_allowed_origins(os.getenv(FRONTEND_ALLOWED_ORIGINS_ENV))

app.add_middleware(GZipMiddleware, minimum_size=1000)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ALLOWED_ORIGINS,
    allow_origin_regex=FRONTEND_DEV_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_map_cache_headers(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path in {"/api/map/no2/metadata", "/api/map/no2/grid/metadata"}:
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", MAP_METADATA_CACHE_CONTROL)
    elif path.startswith("/api/map/no2/grid/") and path.endswith(".json"):
        response.headers["Cache-Control"] = response.headers.get("Cache-Control", MAP_GRID_DATA_CACHE_CONTROL)
    return response

PNG_1PX = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p94AAAAASUVORK5CYII=")

API_ROUTES = [
    "/healthz",
    "/api/dataset/country-pwe",
    "/api/dataset/cities-pwe",
    "/api/dataset/health-impact",
    "/api/dataset/summary",
    "/api/dataset/seasonal-trend",
    "/api/dataset/adapted",
    "/api/map/no2/metadata",
    "/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt",
    "/api/map/no2/grid/metadata",
    "/api/map/no2/grid/{season}/{year}.json",
    "/api/dashboard/summary",
    "/api/no2/annual",
    "/api/no2/monthly",
    "/api/no2/hotspots",
    "/api/cities/npwei",
    "/api/health/summary",
    "/api/reference",
]


@app.get("/")
def get_root() -> dict[str, object]:
    return {
        "name": app.title,
        "status": "ok",
        "version": app.version,
        "health": "/healthz",
        "docs": "/docs",
        "api": API_ROUTES,
    }


@app.get("/favicon.ico", include_in_schema=False)
@app.get("/favicon.png", include_in_schema=False)
def get_favicon() -> Response:
    return Response(PNG_1PX, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/dataset/country-pwe")
def get_dataset_country_pwe() -> dict:
    return raw_dataset("country-pwe")


@app.get("/api/dataset/cities-pwe")
def get_dataset_cities_pwe() -> dict:
    return raw_dataset("cities-pwe")


@app.get("/api/dataset/health-impact")
def get_dataset_health_impact() -> dict:
    return raw_dataset("health-impact")


@app.get("/api/dataset/summary")
def get_dataset_summary() -> dict:
    return raw_dataset("summary")


@app.get("/api/dataset/seasonal-trend")
def get_dataset_seasonal_trend() -> dict:
    return raw_dataset("seasonal-trend")


@app.get("/api/dataset/adapted", response_model=DatasetAdaptedResponse)
def get_dataset_adapted() -> dict:
    return adapted_dataset()


@app.get("/api/map/no2/metadata", response_model=MapTileMetadataResponse, response_model_exclude_none=True)
def get_map_no2_metadata() -> dict | Response:
    try:
        return MapTileMetadataResponse.model_validate(map_tile_metadata()).model_dump(exclude_none=True)
    except FileNotFoundError:
        return Response(status_code=204)


@app.get("/api/map/no2/tiles/{season}/{year}/{z}/{x}/{y}.mvt")
def get_map_no2_tile(season: str, year: int, z: int, x: int, y: int) -> Response:
    tile = read_map_tile(season=season, year=year, z=z, x=x, y=y)
    headers = {"Cache-Control": "public, max-age=86400, immutable"}
    if tile is None:
        return Response(status_code=204, headers=headers)

    return Response(
        tile,
        media_type=MAP_TILE_MEDIA_TYPE,
        headers=headers,
    )


@app.get("/api/map/no2/grid/metadata", response_model=MapGridMetadataResponse, response_model_exclude_none=True)
def get_map_no2_grid_metadata() -> dict | Response:
    try:
        return MapGridMetadataResponse.model_validate(no2_grid_metadata()).model_dump(exclude_none=True)
    except FileNotFoundError:
        return Response(status_code=204)


@app.get("/api/map/no2/grid/{season}/{year}.json")
def get_map_no2_grid(season: str, year: int) -> dict:
    return read_no2_grid(season=season, year=year)


@app.get("/api/dashboard/summary", response_model=SummaryResponse)
def get_dashboard_summary(
    country_id: str = Query("all", alias="countryId"),
    year: int = 2024,
    month: int | None = None,
    season: str = "all",
) -> dict:
    return dashboard_summary(country_id, year, month, season)  # type: ignore[arg-type]


@app.get("/api/no2/annual", summary="Aggregate annual NO2 summary values, not map pixels")
def get_no2_annual(country_id: str = Query("all", alias="countryId"), year: int | None = None) -> list[dict]:
    return annual_metrics(country_id, year)


@app.get("/api/no2/monthly", summary="Aggregate monthly NO2 summary values, not map pixels")
def get_no2_monthly(
    country_id: str = Query("all", alias="countryId"),
    year: int = 2024,
    month: int | None = None,
    season: str = "all",
) -> list[dict]:
    return monthly_metrics(country_id, year, month, season)  # type: ignore[arg-type]


@app.get("/api/no2/hotspots", summary="Aggregate city hotspot summaries, not map pixels")
def get_no2_hotspots(country_id: str = Query("all", alias="countryId")) -> list[dict]:
    return hotspots(country_id)


@app.get("/api/no2/country/{country_id}")
def get_country_no2(country_id: str, year: int = 2024) -> dict:
    country = next(country for country in COUNTRIES if country.id == country_id)
    return {
        "country": country.__dict__,
        "annual": annual_metrics(country_id, None),
        "monthly": monthly_metrics(country_id, year),
        "hotspots": hotspots(country_id),
    }


@app.get("/api/fire/monthly")
def get_fire_monthly(country_id: str = Query("all", alias="countryId"), year: int = 2024) -> list[dict]:
    return [
        {"countryId": row["countryId"], "year": row["year"], "month": row["month"], "fireCount": row["fireCount"]}
        for row in monthly_metrics(country_id, year)
    ]


@app.get("/api/fire/hotspots")
def get_fire_hotspots(country_id: str = Query("all", alias="countryId")) -> list[dict]:
    return sorted(hotspots(country_id), key=lambda row: row["fireIntensity"], reverse=True)


@app.get("/api/exposure/population")
def get_population_exposure(country_id: str = Query("all", alias="countryId"), year: int = 2024) -> list[dict]:
    return [
        {"countryId": row["countryId"], "year": row["year"], "month": row["month"], "populationExposure": row["populationExposure"]}
        for row in monthly_metrics(country_id, year)
    ]


@app.get("/api/exposure/country/{country_id}")
def get_country_exposure(country_id: str, year: int = 2024) -> dict:
    monthly = monthly_metrics(country_id, year)
    return {
        "countryId": country_id,
        "year": year,
        "populationExposure": round(sum(row["populationExposure"] for row in monthly), 1),
        "ranking": [row for row in country_ranking(year) if row["id"] == country_id][0],
    }


@app.get("/api/cities/npwei")
def get_cities_npwei(season: str = "all", country_id: str = Query("all", alias="countryId")) -> list[dict]:
    selected_season = season_to_web_data(season)  # type: ignore[arg-type]
    rows = city_rows(selected_season)
    return [row for row in rows if country_id == "all" or row["countryId"] == country_id]


@app.get("/api/health/summary")
def get_health_summary(season: str = "all") -> dict:
    selected_season = season_to_web_data(season)  # type: ignore[arg-type]
    return health_impact()[selected_season]


@app.get("/api/health/risk-tiers")
def get_health_risk_tiers(season: str = "all") -> list[dict]:
    selected_season = season_to_web_data(season)  # type: ignore[arg-type]
    return health_risk_tier_rows(selected_season)


@app.get("/api/no2/countries", summary="Aggregate country NO2 summaries, not map pixels")
def get_no2_countries(season: str = "all") -> list[dict]:
    selected_season = season_to_web_data(season)  # type: ignore[arg-type]
    return country_rows(selected_season)


@app.get("/api/reference")
def get_reference() -> dict:
    return {
        "countries": [country.__dict__ for country in COUNTRIES],
        "cities": [city.__dict__ for city in CITIES],
        "dataset": {
            "files": list(DATASET_FILES.values()),
            "summary": dataset_summary(),
        },
    }


@app.get("/tiles/no2/{z}/{x}/{y}")
def get_no2_tile(z: int, x: int, y: int) -> Response:
    return Response(PNG_1PX, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.get("/tiles/fire/{z}/{x}/{y}")
def get_fire_tile(z: int, x: int, y: int) -> Response:
    return Response(PNG_1PX, media_type="image/png", headers={"Cache-Control": "public, max-age=3600"})


@app.post("/api/reports/generate", response_model=ReportResponse)
def generate_report(request: ReportRequest) -> ReportResponse:
    summary = dashboard_summary(request.countryId, request.year, None, request.season)  # type: ignore[arg-type]
    country_name = "West Africa"
    if request.countryId != "all":
        country_name = next(country.name for country in COUNTRIES if country.id == request.countryId)

    return ReportResponse(
        title=f"{country_name} NO2 exposure briefing, {request.year}",
        summary=(
            f"Mean NO2 is {summary['meanNo2']} ppb with population exposure "
            f"{summary['populationExposure']} and {summary['fireCount']} active fire detections."
        ),
        assumptions=[
            "Deterministic sample data is used for the MVP browser demo.",
            "Dry season is November through April.",
            "Population exposure equals NO2 ppb multiplied by exposed population in millions.",
        ],
    )
