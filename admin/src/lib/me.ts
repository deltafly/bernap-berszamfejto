/**
 * Szerver-oldali fetch a /v1/me endpointról a cookie-tárolt JWT-vel.
 * Server Component-ekből hívható.
 */
import { getToken } from './auth';
import { apiServerFetch } from './api';

export interface MeData {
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

export async function getMe(): Promise<MeData | null> {
  const token = await getToken();
  if (!token) return null;
  try {
    return await apiServerFetch<MeData>('/v1/me', token);
  } catch {
    return null;
  }
}
