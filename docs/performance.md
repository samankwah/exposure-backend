# Performance

- Frontend fixtures are deterministic and small enough for instant local interactivity.
- Map rendering uses deck.gl WebGL layers so hotspot rendering can scale beyond DOM markers.
- Production NO2 and fire tiles should be precomputed and cached behind CDN rules.
- API routes should add Redis-backed cache keys by `countryId`, `year`, `month`, and `season`.
- PostGIS spatial indexes are included for country, city, and hotspot geometry.
