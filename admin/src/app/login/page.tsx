'use client';

import { useActionState } from 'react';
import { loginAction } from '@/lib/actions';

export default function LoginPage() {
  const [state, formAction, pending] = useActionState(loginAction, null);

  return (
    <div className="min-h-screen flex items-center justify-center px-6">
      <div className="w-full max-w-md">
        <div className="eyebrow mb-2">BÉRSZÁMFEJTŐ · ADMIN</div>
        <h1 className="text-4xl font-bold tracking-tight mb-1">
          Belépés.
        </h1>
        <p className="text-text-secondary mb-8">
          HR, könyvelő, vagy adminisztrátor.
        </p>

        <form action={formAction} className="flex flex-col gap-4">
          <div className="flex flex-col gap-2">
            <label className="eyebrow" htmlFor="username">Email</label>
            <input
              id="username"
              name="username"
              type="email"
              required
              autoComplete="username"
              autoFocus
              disabled={pending}
              className="bg-bg-card border border-border rounded-lg px-4 py-3 text-text-primary outline-none focus:border-accent transition"
              placeholder="hr@cég.hu"
            />
          </div>

          <div className="flex flex-col gap-2">
            <label className="eyebrow" htmlFor="password">Jelszó</label>
            <input
              id="password"
              name="password"
              type="password"
              required
              autoComplete="current-password"
              disabled={pending}
              className="bg-bg-card border border-border rounded-lg px-4 py-3 text-text-primary outline-none focus:border-accent transition"
            />
          </div>

          {state?.error && (
            <div className="text-danger font-mono text-sm bg-danger/5 border border-danger/30 rounded-lg px-3 py-2">
              {state.error}
            </div>
          )}

          <button
            type="submit"
            disabled={pending}
            className="bg-accent hover:bg-accent-hover disabled:bg-bg-card disabled:text-text-tertiary text-white font-semibold rounded-lg py-3 transition mt-2"
          >
            {pending ? 'Bejelentkezés...' : 'Belépés'}
          </button>
        </form>

        <div className="mt-12 eyebrow text-text-disabled">
          v0.1.0 · 2026
        </div>
      </div>
    </div>
  );
}
