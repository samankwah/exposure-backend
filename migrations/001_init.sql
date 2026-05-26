CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS countries (
  id TEXT PRIMARY KEY,
  iso3 TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  region TEXT NOT NULL,
  population BIGINT NOT NULL,
  geom GEOMETRY(MULTIPOLYGON, 4326)
);

CREATE TABLE IF NOT EXISTS cities (
  id TEXT PRIMARY KEY,
  country_id TEXT NOT NULL REFERENCES countries(id),
  name TEXT NOT NULL,
  population BIGINT NOT NULL,
  geom GEOMETRY(POINT, 4326)
);

CREATE TABLE IF NOT EXISTS no2_monthly (
  id BIGSERIAL PRIMARY KEY,
  country_id TEXT NOT NULL REFERENCES countries(id),
  year INTEGER NOT NULL,
  month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
  season TEXT NOT NULL CHECK (season IN ('dry', 'wet')),
  no2_ppb NUMERIC(8, 2) NOT NULL,
  population_exposure NUMERIC(14, 2) NOT NULL,
  UNIQUE(country_id, year, month)
);

CREATE TABLE IF NOT EXISTS fire_monthly (
  id BIGSERIAL PRIMARY KEY,
  country_id TEXT NOT NULL REFERENCES countries(id),
  year INTEGER NOT NULL,
  month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
  fire_count INTEGER NOT NULL,
  UNIQUE(country_id, year, month)
);

CREATE TABLE IF NOT EXISTS hotspots (
  id TEXT PRIMARY KEY,
  country_id TEXT NOT NULL REFERENCES countries(id),
  city_id TEXT REFERENCES cities(id),
  label TEXT NOT NULL,
  no2_ppb NUMERIC(8, 2) NOT NULL,
  fire_intensity NUMERIC(8, 2) NOT NULL,
  population_exposure NUMERIC(14, 2) NOT NULL,
  geom GEOMETRY(POINT, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS countries_geom_gix ON countries USING GIST (geom);
CREATE INDEX IF NOT EXISTS cities_geom_gix ON cities USING GIST (geom);
CREATE INDEX IF NOT EXISTS hotspots_geom_gix ON hotspots USING GIST (geom);
CREATE INDEX IF NOT EXISTS no2_monthly_country_year_idx ON no2_monthly (country_id, year);
CREATE INDEX IF NOT EXISTS fire_monthly_country_year_idx ON fire_monthly (country_id, year);
