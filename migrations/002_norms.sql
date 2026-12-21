CREATE TABLE climate_norms(city_id INTEGER NOT NULL REFERENCES cities(id) ON DELETE CASCADE,
  month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12), temp REAL, precip REAL, PRIMARY KEY(city_id, month));
