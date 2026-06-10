from __future__ import annotations

from base64 import b64decode

from fastapi import FastAPI, Query, Response
from fastapi.middleware.cors import CORSMiddleware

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
from .schemas import ReportRequest, ReportResponse, SummaryResponse

app = FastAPI(title="West Africa NO2 Exposure API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

PNG_1PX = b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p94AAAAASUVORK5CYII=")

API_ROUTES = [
    "/healthz",
    "/api/dataset/country-pwe",
    "/api/dataset/cities-pwe",
    "/api/dataset/health-impact",
    "/api/dataset/summary",
    "/api/dataset/seasonal-trend",
    "/api/dataset/adapted",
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


@app.get("/api/dataset/adapted")
def get_dataset_adapted() -> dict:
    return adapted_dataset()


@app.get("/api/dashboard/summary", response_model=SummaryResponse)
def get_dashboard_summary(
    country_id: str = Query("all", alias="countryId"),
    year: int = 2024,
    month: int | None = None,
    season: str = "all",
) -> dict:
    return dashboard_summary(country_id, year, month, season)  # type: ignore[arg-type]


@app.get("/api/no2/annual")
def get_no2_annual(country_id: str = Query("all", alias="countryId"), year: int | None = None) -> list[dict]:
    return annual_metrics(country_id, year)


@app.get("/api/no2/monthly")
def get_no2_monthly(
    country_id: str = Query("all", alias="countryId"),
    year: int = 2024,
    month: int | None = None,
    season: str = "all",
) -> list[dict]:
    return monthly_metrics(country_id, year, month, season)  # type: ignore[arg-type]


@app.get("/api/no2/hotspots")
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


@app.get("/api/no2/countries")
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
