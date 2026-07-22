-- ============================================================================
-- Migration 024: 2025. évi XVI. törvény implementációja
-- ============================================================================
-- Két kapcsolódó újítás:
--
--   (A) CSED / GYED / ÖFD adómentesség (XVI. tv. 1. §, Szja-alap-csökkentő)
--       Új DB-oszlop a `pay_run_calculation` táblába a kifizetett ellátás
--       kedvezmény-összegének tárolására.
--
--   (B) Vht. dinamikus mentesített összeg (XVI. tv. 6-7. §, Vht. módosítása)
--       Új `tax_constant_kind` enum-érték (`vht_net_exempt_limit`)
--       Új konstans-értékek 2025-re (116 029 Ft) és 2026-ra (kiszámolva).
--
-- Mindkét új rendelkezés 2025.07.01-i hatálybalépésű, csak a 2025.06.30
-- után indult végrehajtásokra alkalmazandó.
-- ============================================================================

-- 1. Új DB-oszlop a CSED/GYED/ÖFD kedvezményre
ALTER TABLE pay_run_calculation
  ADD COLUMN IF NOT EXISTS csed_gyed_ofd_credit numeric(12,2) NOT NULL DEFAULT 0;

-- 2. tax_constant_kind enum-bővítés
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'vht_net_exempt_limit';

-- 3. Vht. mentesített-összeg konstansok
BEGIN;

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('vht_net_exempt_limit', '2025-07-01', '2025-12-31', 116029,
 'Min.bér 60% nettó értéke. 290 800 × 0.60 × (1-0.185-0.15) = 116 029. Vht. 65/B § (2025/XVI tv.).')
ON CONFLICT DO NOTHING;

-- 2026: 322 800 × 0.60 × 0.665 = 128 797 Ft (kerekítve 128 800).
-- A pontos érték a 2026-os hatályos jogszabály-frissítés szerint igazolandó.
INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
('vht_net_exempt_limit', '2026-01-01', NULL, 128800,
 'Min.bér 60% nettó értéke 2026-ra. 322 800 × 0.60 × 0.665 = 128 797 ≈ 128 800. Vht. új-szabály szerint dinamikus.')
ON CONFLICT DO NOTHING;

COMMIT;
