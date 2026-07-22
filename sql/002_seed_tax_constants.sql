-- ============================================================================
-- Seed: Magyar adójogi konstansok 2026 — VÁZ
-- ============================================================================
-- FONTOS: Az alábbi értékek INDIKATÍVAK / MINTAÉRTÉKEK.
-- Üzembe helyezés előtt MINDEN érték ellenőrzendő a NAV / SZJA-tv. /
-- TBJ-tv. aktuális hatályos rendelkezései alapján!
--
-- A `tax_constants` tábla dátumtartománnyal tárolja az értékeket; új év =
-- új sorok beillesztése; régi sorokon `valid_to` zárás.
-- ============================================================================

BEGIN;

-- 2025-ös záróértékek (példa — pontos értékek hatályos jogszabályból!)
-- Ezeket azért adjuk meg, mert visszamenőleg számolni is kell tudni.

INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES

-- Minimálbér / garantált bérminimum
('minimum_wage_gross',                        '2025-01-01', '2025-12-31', 290800,    'ELLENŐRIZD: 2025-ös minimálbér'),
('guaranteed_minimum_wage_gross',             '2025-01-01', '2025-12-31', 348800,    'ELLENŐRIZD: 2025-ös GBM'),

-- Adókulcsok (jogszabály-szerű, általában nem évente változnak)
('tax_advance_rate_percent',                  '2025-01-01', NULL,        15.0000,   'SZJA-előleg kulcsa, 15%'),
('tbj_rate_percent',                          '2025-01-01', NULL,        18.5000,   'Társadalombiztosítási járulék — egyéni'),
('pension_contribution_rate_percent',         '2025-01-01', NULL,        10.0000,   'Nyugdíjjárulék (TBJ-ben benne)'),
('health_insurance_in_kind_rate_percent',     '2025-01-01', NULL,         4.0000,   'Természetbeni egészségbiztosítási járulék'),
('health_insurance_cash_rate_percent',        '2025-01-01', NULL,         3.0000,   'Pénzbeli egészségbiztosítási járulék'),
('labor_market_contribution_rate_percent',    '2025-01-01', NULL,         1.5000,   'Munkaerő-piaci járulék'),
('szocho_rate_percent',                       '2025-01-01', NULL,        13.0000,   'Szociális hozzájárulási adó'),
('vocational_contribution_rate_percent',      '2025-01-01', NULL,         0.0000,   '2024-től beolvadt a SZHO-ba; csak régi évekre kell'),

-- Családi kedvezmény havi összegei (eltartottanként)
('family_allowance_per_eligible_child_1',     '2025-01-01', '2025-12-31',  66670,    '1 eltartott esetén Ft/hó/fő'),
('family_allowance_per_eligible_child_2',     '2025-01-01', '2025-12-31', 133330,    '2 eltartott esetén Ft/hó/fő'),
('family_allowance_per_eligible_child_3plus', '2025-01-01', '2025-12-31', 220000,    '3 vagy több eltartott esetén Ft/hó/fő'),

-- Egyéb kedvezmények cap-jei
('young_under_25_tax_exempt_cap_monthly',     '2025-01-01', '2025-12-31', 656785,    'ELLENŐRIZD: 25 alatti SZJA-mentesség havi cap (átlagkereset)'),
('young_mother_under_30_tax_exempt_cap_monthly', '2025-01-01', '2025-12-31', 656785, 'ELLENŐRIZD: 30 alatti anyák kedv.'),
('mother_of_four_tax_credit_cap_monthly',     '2025-01-01', NULL,         0,         'Nincs cap — 4 gyermekes anyák teljes SZJA-mentesség'),
('newlywed_tax_credit_monthly',               '2025-01-01', NULL,         5000,      'ELLENŐRIZD: első házasok havi adókedv. Ft'),
('severely_disabled_tax_credit_monthly',      '2025-01-01', NULL,         13520,     'ELLENŐRIZD: súlyos fogyatékos havi adókedv. Ft'),

-- Kerekítés
('rounding_unit',                             '2025-01-01', NULL,         5,         '5 Ft-ra kerekít (régen 1; 1-2 Ft érme megszűnt)'),

-- Munkaidő
('standard_monthly_workdays',                 '2025-01-01', NULL,        21,         'Átlag havi munkanapok'),
('standard_monthly_workhours',                '2025-01-01', NULL,       174,         'Pótlékok óradíj-osztója'),

-- Betegszabadság
('sick_leave_max_days_yearly',                '2025-01-01', NULL,        15,         'Max. munkáltatói betegszabadság/év'),

-- EHO küszöb
('eho_threshold_yearly',                      '2025-01-01', NULL,    450000,         'ELLENŐRIZD: EHO foglalkoztatói küszöb'),

-- EKHO
('ekho_15_rate_percent',                      '2025-01-01', NULL,        15.0000,   'EKHO 15% kulcs'),
('ekho_111_rate_percent',                     '2025-01-01', NULL,        11.1000,   'EKHO 11.1% kulcs'),

-- KIVA
('kiva_rate_percent',                         '2025-01-01', NULL,        10.0000,   'ELLENŐRIZD: KIVA kulcs');

-- 2026-os értékek — VÁRJÁK A HIVATALOS SZÁMOK PUBLIKÁLÁSÁT
-- Pl. amikor a kormány publikálja a 2026-os minimálbért:
-- INSERT INTO tax_constants (kind, valid_from, valid_to, value_numeric, notes) VALUES
-- ('minimum_wage_gross', '2026-01-01', '2026-12-31', <új érték>, 'Forrás: <jogszabály>');
-- Ekkor a 2025-ös sor valid_to-ja már korábban beállítva (2025-12-31).

COMMIT;

-- ============================================================================
-- Ellenőrzés: aktuális minimálbér adott napra
-- ============================================================================
-- SELECT get_tax_constant('minimum_wage_gross', '2025-06-15');  -- 290800
-- SELECT get_tax_constant('minimum_wage_gross', '2026-01-15');  -- NULL (még nincs feltöltve)
