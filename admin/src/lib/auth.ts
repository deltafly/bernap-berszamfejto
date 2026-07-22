/**
 * Auth — JWT HTTP-only cookie-ban.
 * A server-side hívások a cookie-ból olvassák, a client-side kódhoz pedig
 * a /api/proxy egészíti ki a Bearer-t.
 */
import { cookies } from 'next/headers';

const TOKEN_COOKIE = 'auth_token';

export async function getToken(): Promise<string | undefined> {
  const c = await cookies();
  return c.get(TOKEN_COOKIE)?.value;
}

export async function setTokenCookie(token: string, expiresInSec: number): Promise<void> {
  const c = await cookies();
  c.set(TOKEN_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === 'production',
    sameSite: 'lax',
    maxAge: expiresInSec,
    path: '/',
  });
}

export async function clearTokenCookie(): Promise<void> {
  const c = await cookies();
  c.delete(TOKEN_COOKIE);
}
