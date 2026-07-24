/**
 * REST API kliens — a backend (FastAPI) eléréséhez.
 *
 * Minden authenticated request-hez automatikusan beteszi a JWT-t a header-be.
 * Ha 401-et kapunk, kitisztítjuk a token-t és visszairányítunk a login-ra.
 */
import { storage } from './storage';

const TOKEN_KEY = 'auth_token';
const API_BASE_KEY = 'api_base';
const DEFAULT_API = 'http://localhost:8000'; // dev

export class ApiError extends Error {
  constructor(public status: number, public detail: string) {
    super(detail);
  }
}

async function getApiBase(): Promise<string> {
  return (await storage.get(API_BASE_KEY)) ?? DEFAULT_API;
}

export async function setApiBase(url: string): Promise<void> {
  await storage.set(API_BASE_KEY, url);
}

export async function getToken(): Promise<string | null> {
  return await storage.get(TOKEN_KEY);
}

export async function saveToken(token: string): Promise<void> {
  await storage.set(TOKEN_KEY, token);
}

export async function clearToken(): Promise<void> {
  await storage.remove(TOKEN_KEY);
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  body?: unknown;
  authenticated?: boolean;
}

export async function apiRequest<T = unknown>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, authenticated = true } = opts;
  const base = await getApiBase();
  const url = `${base}${path}`;

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
  };

  if (authenticated) {
    const token = await getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(url, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 204) return undefined as T;

  const text = await res.text();
  let parsed: unknown = null;
  try {
    parsed = text ? JSON.parse(text) : null;
  } catch {
    parsed = text;
  }

  if (!res.ok) {
    const detail =
      typeof parsed === 'object' && parsed && 'detail' in parsed
        ? String((parsed as { detail: unknown }).detail)
        : `HTTP ${res.status}`;
    throw new ApiError(res.status, detail);
  }

  return parsed as T;
}

/* ============================================================================
   Magas-szintű API hívások
============================================================================ */

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export async function login(username: string, password: string): Promise<LoginResponse> {
  // OAuth2 password flow — form-data, nem JSON
  const base = await getApiBase();
  const formData = new URLSearchParams({ username, password });
  const res = await fetch(`${base}/v1/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: formData.toString(),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new ApiError(res.status, text || 'Sikertelen bejelentkezés');
  }
  return await res.json();
}

export interface ClockRequest {
  direction: 'clock_in' | 'clock_out';
  kind: 'mobile_nfc' | 'mobile_qr' | 'mobile_manual';
  nfc_tag_uid?: string;
  qr_secret?: string;
  gps_lat?: number;
  gps_lng?: number;
  device_id?: string;
  notes?: string;
}

export interface TimeEntry {
  id: string;
  employee_id: string;
  direction: 'clock_in' | 'clock_out';
  kind: string;
  recorded_at: string;
  effective_at: string;
}

export interface MeResponse {
  user_id: string;
  email: string | null;
  display_name: string;
  tenant_id: string;
  tenant_name: string;
  roles: string[];
  companies: Array<{ id: string; name: string; tax_number: string | null }>;
  employee: {
    id: string;
    full_name: string;
    personnel_number: string | null;
    company_id: string;
    company_name: string;
  } | null;
}

export async function getMe(): Promise<MeResponse> {
  return await apiRequest<MeResponse>('/v1/me');
}

export async function clock(req: ClockRequest): Promise<TimeEntry> {
  return await apiRequest<TimeEntry>('/v1/time-entries/clock', {
    method: 'POST',
    body: req,
  });
}

export async function getTodayEntries(): Promise<TimeEntry[]> {
  return await apiRequest<TimeEntry[]>('/v1/time-entries/me/today');
}

/* ============================================================================
   Szabadság-igénylés (dolgozói önkiszolgálás)
============================================================================ */

export interface TimeOffType {
  id: string;
  code: string;
  name: string;
  is_paid: boolean;
  requires_doctor_note: boolean;
}

export interface TimeOffRequestCreate {
  time_off_type_id: string;
  start_date: string; // YYYY-MM-DD
  end_date: string; // YYYY-MM-DD
  decision_note?: string;
}

export type TimeOffState =
  | 'draft'
  | 'submitted'
  | 'approved'
  | 'rejected'
  | 'cancelled'
  | 'cancellation_requested';

export interface TimeOffRequestMine {
  id: string;
  time_off_type_id: string;
  type_code: string;
  type_name: string;
  start_date: string;
  end_date: string;
  working_days_count: string | null;
  state: TimeOffState;
  decision_note: string | null;
  created_at: string;
}

export async function getTimeOffTypes(): Promise<TimeOffType[]> {
  return await apiRequest<TimeOffType[]>('/v1/time-off-requests/types');
}

// A POST /time-off-requests válasza (szerver: TimeOffRequestOut) — NEM tartalmaz
// type_code/type_name mezőt (az csak a /mine listában van).
export interface TimeOffRequestCreated {
  id: string;
  employee_id: string;
  time_off_type_id: string;
  start_date: string;
  end_date: string;
  working_days_count: string | null;
  state: TimeOffState;
  decision_note: string | null;
  created_at: string;
}

export async function getMyTimeOffRequests(): Promise<TimeOffRequestMine[]> {
  return await apiRequest<TimeOffRequestMine[]>('/v1/time-off-requests/mine');
}

export async function submitTimeOffRequest(
  req: TimeOffRequestCreate,
): Promise<TimeOffRequestCreated> {
  return await apiRequest<TimeOffRequestCreated>('/v1/time-off-requests', {
    method: 'POST',
    body: req,
  });
}
