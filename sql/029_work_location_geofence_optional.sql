-- 029: work_location geofence (center_lat, center_lng) opcionálissá tétele
--
-- Üzleti igény: új munkahely felvehető legyen GPS-koordináta nélkül is.
-- A clock-in geofence-ellenőrzése (services/geofence.py) a NULL-koordos
-- rekordokat kiszűri — ezen a helyen nem történik GPS-validáció.
--
-- Korábban (014_rota_geofence.sql) NOT NULL volt; ezt feloldjuk.
-- Visszavonás (rollback):
--   UPDATE work_location SET center_lat = 0, center_lng = 0
--     WHERE center_lat IS NULL OR center_lng IS NULL;
--   ALTER TABLE work_location ALTER COLUMN center_lat SET NOT NULL;
--   ALTER TABLE work_location ALTER COLUMN center_lng SET NOT NULL;

ALTER TABLE work_location ALTER COLUMN center_lat DROP NOT NULL;
ALTER TABLE work_location ALTER COLUMN center_lng DROP NOT NULL;
