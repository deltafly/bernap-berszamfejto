'use server';

import { redirect } from 'next/navigation';
import { setTokenCookie, clearTokenCookie } from '@/lib/auth';

const BACKEND_URL = process.env.BACKEND_URL ?? 'http://localhost:8000';

export async function loginAction(_prev: { error?: string } | null, formData: FormData): Promise<{ error?: string }> {
  const username = String(formData.get('username') ?? '').trim();
  const password = String(formData.get('password') ?? '');

  if (!username || !password) {
    return { error: 'Email és jelszó kötelező' };
  }

  const body = new URLSearchParams({ username, password });
  let res: Response;
  try {
    res = await fetch(`${BACKEND_URL}/v1/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: body.toString(),
      cache: 'no-store',
    });
  } catch (err) {
    return { error: `Backend nem elérhető: ${BACKEND_URL}` };
  }

  if (!res.ok) {
    const text = await res.text();
    return { error: `Sikertelen bejelentkezés: ${text || res.status}` };
  }

  const data = await res.json();
  await setTokenCookie(data.access_token, data.expires_in ?? 28800);
  redirect('/dashboard');
}

export async function logoutAction(): Promise<void> {
  await clearTokenCookie();
  redirect('/login');
}
