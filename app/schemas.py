from pydantic import BaseModel


class SummaryResponse(BaseModel):
    meanNo2: float
    deltaNo2: float
    populationExposure: float
    fireCount: int
    hotspotThreshold: float
    topQuartileHotspots: int


class ReportRequest(BaseModel):
    countryId: str = "all"
    year: int = 2025
    season: str = "all"


class ReportResponse(BaseModel):
    title: str
    summary: str
    assumptions: list[str]
