/**
 * REST API kliens a FastAPI backend felé.
 *
 * Stratégia:
 *   - Client-oldali kódból a `/api/proxy/...` Next.js Route Handler-en megyünk
 *     keresztül, ami olvassa a HTTP-only cookie-t és továbbítja a Bearer-t.
 *   - Server Component-ekből közvetlenül hívjuk a backend-et a cookie-ból
 *     olvasott tokennel.
 */

const BACKEND_URL = process.env.BACKEND_URL ?? process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export class ApiError extends Error {
  constructor(public status: number, public detail: string) {
    super(detail);
  }
}

/* === Server-side: közvetlenül hívja a backend-et === */

export async function apiServerFetch<T>(
  path: string,
  token: string | undefined,
  init: RequestInit = {}
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...(init.headers as Record<string, string>),
  };
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${BACKEND_URL}${path}`, {
    ...init,
    headers,
    cache: 'no-store',
  });

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let parsed: unknown = null;
  try { parsed = text ? JSON.parse(text) : null; } catch { parsed = text; }

  if (!res.ok) {
    const detail =
      typeof parsed === 'object' && parsed && 'detail' in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new ApiError(res.status, detail);
  }
  return parsed as T;
}

/* === Client-side: a Next.js proxyn megy keresztül === */

export async function apiClientFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    ...(init.headers as Record<string, string>),
  };

  const res = await fetch(`/api/proxy${path}`, {
    ...init,
    headers,
    credentials: 'include',
  });

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let parsed: unknown = null;
  try { parsed = text ? JSON.parse(text) : null; } catch { parsed = text; }

  if (!res.ok) {
    const detail =
      typeof parsed === 'object' && parsed && 'detail' in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new ApiError(res.status, detail);
  }
  return parsed as T;
}

/* === DTO típusok (a backend pydantic schema-jával egyezik) === */

export interface Employee {
  id: string;
  tenant_id: string;
  company_id: string;
  personnel_number?: string;
  last_name: string;
  first_name: string;
  email?: string;
  phone_e164?: string;
  is_active: boolean;
  created_at: string;
}

export interface ClockedInRow {
  employee_id: string;
  full_name: string;
  last_clock_at: string;
  last_direction: string;
}

export interface TimeOffRequest {
  id: string;
  employee_id: string;
  time_off_type_id: string;
  start_date: string;
  end_date: string;
  working_days_count?: number;
  state: string;
  decision_note?: string;
  created_at: string;
}

/* === További DTO-k a teljes UI-hoz === */

export interface Company {
  id: string;
  tenant_id: string;
  name: string;
  tax_number: string | null;
  company_registration_number?: string | null;
  address_postal_code?: string | null;
  address_city?: string | null;
  address_street_name?: string | null;
  address_house_number?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  bank_account_number?: string | null;
  representative_name?: string | null;
  representative_title?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface PayRun {
  id: string;
  tenant_id: string;
  company_id: string;
  employment_id: string;
  period_year: number;
  period_month: number;
  state: string;
  created_at: string;
}

export interface DocumentType {
  code: string;
  label_hu: string;
  description: string;
  requires_employment: boolean;
  needs_pay_history: number;
}

export interface CafeteriaElement {
  id: string;
  company_id: string;
  code: string;
  name: string;
  tax_category: 'tax_free' | 'fringe_benefit' | 'specified' | 'wage_income';
  yearly_limit_amount: string | null;
  monthly_limit_amount: string | null;
  szja_rate: string;
  szocho_rate: string;
  multiplier: string;
  legal_reference: string;
  is_active: boolean;
}

export interface CafeteriaAllocation {
  id: string;
  employee_id: string;
  cafeteria_element_id: string;
  tax_year: number;
  allocated_amount: string;
  used_amount: string;
  status: string;
}

export interface WageAdvance {
  id: string;
  employee_id: string;
  advance_amount: string;
  purpose: string | null;
  installment_count: number;
  monthly_installment: string;
  start_repayment_year: number;
  start_repayment_month: number;
  status: 'pending' | 'paid_out' | 'completed' | 'cancelled';
  total_repaid: string;
  remaining_balance: string;
  request_date: string;
}

export interface WorkLocation {
  id: string;
  company_id: string;
  name: string;
  address: string | null;
  center_lat: string;
  center_lng: string;
  radius_meters: number;
  is_active: boolean;
}

export interface ShiftAssignment {
  id: string;
  employee_id: string;
  shift_pattern_id: string | null;
  work_location_id: string | null;
  shift_date: string;
  start_time: string;
  end_time: string;
  break_minutes: number;
  is_published: boolean;
}

export interface NavSubmission {
  id: string;
  form_kind: string;
  period_year: number;
  period_month: number | null;
  status: 'draft' | 'submitted' | 'accepted' | 'rejected';
  nav_reference?: string | null;
  submitted_at: string | null;
  generated_at: string;
}
