# API

Base path: `http://localhost:8000`

| Route | Purpose |
| --- | --- |
| `GET /api/dashboard/summary` | KPI totals for selected country, year, month, and season. |
| `GET /api/no2/annual` | Annual NO2 and exposure metrics. |
| `GET /api/no2/monthly` | Monthly NO2, fire, and population exposure metrics. |
| `GET /api/no2/hotspots` | Ranked NO2 hotspots. |
| `GET /api/no2/country/{id}` | Country detail bundle. |
| `GET /api/fire/monthly` | Monthly fire detections. |
| `GET /api/fire/hotspots` | Fire-ranked hotspot list. |
| `GET /api/exposure/population` | Monthly population exposure. |
| `GET /api/exposure/country/{id}` | Country population exposure summary. |
| `GET /tiles/no2/{z}/{x}/{y}` | Placeholder NO2 tile endpoint. |
| `GET /tiles/fire/{z}/{x}/{y}` | Placeholder fire tile endpoint. |
| `POST /api/reports/generate` | Generate a narrative exposure report. |

Common query parameters: `countryId`, `year`, `month`, and `season`.
