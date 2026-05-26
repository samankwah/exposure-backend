# Scientific Assumptions

- MVP data is deterministic sample data. It is plausible for interaction design, not a scientific product.
- NO2 values are expressed as ppb-like sample units for dashboard readability.
- Dry season is defined as November through April; wet season is May through October.
- Population-weighted exposure is modeled as `NO2 * population / 1,000,000`.
- Hotspots use the selected NO2 distribution top quartile as the threshold.
- Fire and NO2 correlation is represented as a seasonal proxy until live FIRMS and Sentinel-5P joins are enabled.
