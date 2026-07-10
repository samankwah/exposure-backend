from typing import Any

from pydantic import BaseModel, ConfigDict


class FlexibleModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class SummaryResponse(BaseModel):
    meanNo2: float
    deltaNo2: float
    populationExposure: float
    fireCount: int
    hotspotThreshold: float
    topQuartileHotspots: int


class ReportRequest(BaseModel):
    countryId: str = "all"
    year: int = 2024
    season: str = "all"


class ReportResponse(BaseModel):
    title: str
    summary: str
    assumptions: list[str]


class CityPweValue(FlexibleModel):
    lon: float
    lat: float
    country: str
    DJF_pwe: float
    JJA_pwe: float
    Annual_pwe: float
    urban_pop: float
    DJF_npwei: int | None = None
    JJA_npwei: int | None = None
    Annual_npwei: int | None = None
    population_total: float | None = None
    coverage_fraction_mean: float | None = None
    number_obs_mean: float | None = None


class CountryPweValue(FlexibleModel):
    DJF: float
    JJA: float
    Annual: float
    urban_population_millions: float
    total_population_millions: float | None = None


class CityNpweiRow(FlexibleModel):
    annualNpwei: int
    country: str
    countryId: str
    djfNpwei: int
    jjaNpwei: int
    lat: float
    lon: float
    name: str
    id: str
    npwei: int
    pwe: float
    rank: int
    riskColor: str
    riskLabel: str
    riskTone: str
    seasonGap: int
    urbanPop: float


class CountryPweRow(FlexibleModel):
    country: str
    id: str
    npwei: int
    pwe: float
    rank: int
    riskColor: str
    riskLabel: str
    riskTone: str
    urbanPopulationMillions: float


class HealthRiskCountry(BaseModel):
    country: str
    npwei: int


class HealthRiskCity(BaseModel):
    city: str
    country: str
    npwei: int


class HealthSeasonSummary(FlexibleModel):
    wa_npwei: int
    wa_risk_tier: str
    tier_populations_millions: dict[str, float]
    high_risk_population_millions: float
    high_risk_pct_urban: float
    high_risk_countries: list[HealthRiskCountry]
    n_high_risk_countries: int
    high_risk_cities: list[HealthRiskCity]


class WebDataSummary(FlexibleModel):
    wa_pwe_djf: float | None
    wa_pwe_jja: float | None
    wa_pwe_annual: float | None
    years_covered: list[int]
    months_by_year: dict[str, list[int]] | None = None
    partial_years: dict[str, Any] | None = None
    urban_threshold_people_per_km2: float
    total_urban_population: float
    total_population: float
    no2_units: str | None = None
    no2_variable: str | None = None
    population_source: str | None = None
    formula: str | None = None
    npwei_formula: str | None = None
    normalization_scope: str | None = None
    runtime_source: str | None = None


class DatasetAdaptedResponse(FlexibleModel):
    citiesPwe: dict[str, CityPweValue]
    countryPwe: dict[str, CountryPweValue]
    healthImpact: dict[str, HealthSeasonSummary]
    seasonalTrend: dict[str, dict[str, float | None]]
    summary: WebDataSummary
    cityRows: dict[str, list[CityNpweiRow]]
    countryRows: dict[str, list[CountryPweRow]]
    healthRiskTierRows: dict[str, list[dict[str, Any]]]
    seasonalTrendRows: list[dict[str, Any]]
    riskTiers: list[dict[str, Any]]
    seasons: tuple[str, ...] | list[str]


class NumericRange(BaseModel):
    min: float
    max: float


class DisplayNumericRange(NumericRange):
    p02: float | None = None
    p98: float | None = None


class MapTileUnits(BaseModel):
    no2Column: str
    populationCount: str
    pixelExposure: str
    log10PixelExposure: str
    npwei: str


class MapValueRanges(BaseModel):
    no2Column: NumericRange
    populationCount: NumericRange
    pixelExposure: NumericRange
    log10PixelExposure: NumericRange


class MapDisplayValueRanges(BaseModel):
    log10PixelExposure: DisplayNumericRange


class MapDisplayQuantiles(BaseModel):
    field: str | None = None
    lower: float
    upper: float


class VisualPixelExposureThreshold(BaseModel):
    field: str
    minExclusive: float


class MapTileMetadataResponse(FlexibleModel):
    availableYears: list[int]
    availableSeasons: list[str]
    tileUrlTemplate: str
    bounds: list[float]
    minzoom: int
    maxzoom: int
    layerName: str
    valueField: str
    no2Column: NumericRange
    populationCount: NumericRange
    pixelExposure: NumericRange
    log10PixelExposure: NumericRange
    rangesBySeasonYear: dict[str, dict[str, MapValueRanges]] | None = None
    displayLog10PixelExposure: DisplayNumericRange | None = None
    displayRangesBySeasonYear: dict[str, dict[str, MapDisplayValueRanges]] | None = None
    displayQuantiles: MapDisplayQuantiles | None = None
    visualDensityThresholdPeoplePerKm2: float | None = None
    visualPixelExposureMin: float | None = None
    visualPixelExposureThreshold: VisualPixelExposureThreshold | None = None
    featureCounts: dict[str, int] | None = None
    units: MapTileUnits
    generatedAt: str
    seasonYearDefinition: str | None = None


class MapGridMetadataResponse(FlexibleModel):
    availableYears: list[int]
    availableSeasons: list[str]
    dataUrlTemplate: str
    bounds: list[float]
    layerName: str
    valueField: str
    no2Column: NumericRange
    populationCount: NumericRange
    pixelExposure: NumericRange
    log10PixelExposure: NumericRange
    rangesBySeasonYear: dict[str, dict[str, MapValueRanges]] | None = None
    displayLog10PixelExposure: DisplayNumericRange | None = None
    displayRangesBySeasonYear: dict[str, dict[str, MapDisplayValueRanges]] | None = None
    displayQuantiles: MapDisplayQuantiles | None = None
    visualDensityThresholdPeoplePerKm2: float | None = None
    visualPixelExposureMin: float | None = None
    visualPixelExposureThreshold: VisualPixelExposureThreshold | None = None
    featureCounts: dict[str, int] | None = None
    units: MapTileUnits
    generatedAt: str
    seasonYearDefinition: str | None = None
