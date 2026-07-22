-- ============================================================================
-- 012_ekho_efo_constants.sql
-- ----------------------------------------------------------------------------
-- EKHO és EFO mértékek/küszöbök 2026-ra a tax_constant_kind enum-bővítéssel.
-- ============================================================================

-- 1. Enum-bővítés
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'ekho_employee_default_rate';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'ekho_employee_pensioner_rate';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'ekho_employee_intellect_rate';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'ekho_employer_rate';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'ekho_yearly_income_cap';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_charge_agriculture';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_charge_tourism';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_charge_occasional';
ALTER TYPE tax_constant_kind ADD VALUE IF NOT EXISTS 'efo_daily_income_threshold';
