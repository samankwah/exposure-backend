INSERT INTO countries (id, iso3, name, region, population, geom)
VALUES
  ('gha', 'GHA', 'Ghana', 'Gulf of Guinea', 34120000, ST_Multi(ST_MakeEnvelope(-3.35, 4.75, 1.24, 11.2, 4326))),
  ('nga', 'NGA', 'Nigeria', 'Gulf of Guinea', 229200000, ST_Multi(ST_MakeEnvelope(2.68, 4.1, 14.7, 13.9, 4326))),
  ('sen', 'SEN', 'Senegal', 'Sahel Atlantic', 18130000, ST_Multi(ST_MakeEnvelope(-17.55, 12.2, -11.35, 16.7, 4326))),
  ('civ', 'CIV', 'Cote d''Ivoire', 'Mano-Gulf', 31200000, ST_Multi(ST_MakeEnvelope(-8.6, 4.35, -2.5, 10.75, 4326)))
ON CONFLICT (id) DO UPDATE SET
  population = EXCLUDED.population,
  geom = EXCLUDED.geom;

INSERT INTO cities (id, country_id, name, population, geom)
VALUES
  ('accra', 'gha', 'Accra', 2560000, ST_SetSRID(ST_MakePoint(-0.19, 5.56), 4326)),
  ('lagos', 'nga', 'Lagos', 16600000, ST_SetSRID(ST_MakePoint(3.38, 6.52), 4326)),
  ('dakar', 'sen', 'Dakar', 3930000, ST_SetSRID(ST_MakePoint(-17.45, 14.69), 4326)),
  ('abidjan', 'civ', 'Abidjan', 5680000, ST_SetSRID(ST_MakePoint(-4.02, 5.36), 4326))
ON CONFLICT (id) DO UPDATE SET
  population = EXCLUDED.population,
  geom = EXCLUDED.geom;
