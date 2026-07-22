/**
 * Bejelentkezés.
 *
 * Phase 1 (most): email + jelszó (admin/HR/dolgozó-ot egyaránt).
 * Phase 3: telefonszám + SMS OTP — a tényleges flow lesz az éles dolgozói login.
 *
 * A "username" mezőbe email kerül; a backend `POST /v1/auth/login` form-data-t vár.
 */
import { useState } from 'react';
import { login, saveToken, setApiBase } from '../lib/api';
import { errorFeedback, successFeedback } from '../lib/device';

interface LoginPageProps {
  onLoggedIn: () => void;
}

export function LoginPage({ onLoggedIn }: LoginPageProps) {
  const [showSettings, setShowSettings] = useState(false);
  const [apiUrl, setApiUrl] = useState('http://localhost:8000');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (showSettings) {
        await setApiBase(apiUrl.trim());
      }
      const res = await login(username.trim(), password);
      await saveToken(res.access_token);
      await successFeedback();
      onLoggedIn();
    } catch (err) {
      await errorFeedback();
      setError(err instanceof Error ? err.message : 'Sikertelen bejelentkezés');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="screen">
      <div className="screen-body" style={{ justifyContent: 'center' }}>
        <div className="eyebrow" style={{ marginBottom: 8 }}>BÉRSZÁMFEJTŐ</div>
        <h1 className="title-xl" style={{ marginBottom: 32 }}>
          Lépj be<br />a műszakhoz.
        </h1>

        <form onSubmit={submit} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="field">
            <label className="field-label" htmlFor="u">Email vagy törzsszám</label>
            <input
              id="u"
              className="input"
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="kovacs.jozsef@example.hu"
              required
              disabled={busy}
            />
          </div>

          <div className="field">
            <label className="field-label" htmlFor="p">Jelszó</label>
            <input
              id="p"
              className="input"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              disabled={busy}
            />
          </div>

          {showSettings && (
            <div className="field">
              <label className="field-label" htmlFor="api">API cím (fejlesztői)</label>
              <input
                id="api"
                className="input mono"
                style={{ fontSize: 13, letterSpacing: 0, textAlign: 'left', paddingLeft: 16 }}
                type="url"
                value={apiUrl}
                onChange={(e) => setApiUrl(e.target.value)}
                disabled={busy}
              />
            </div>
          )}

          {error && <div className="banner error">{error}</div>}

          <button type="submit" className="btn" disabled={busy} style={{ marginTop: 8 }}>
            {busy ? 'Bejelentkezés...' : 'Belépés'}
          </button>

          <button
            type="button"
            className="btn ghost"
            onClick={() => setShowSettings((v) => !v)}
          >
            {showSettings ? 'Beállítások elrejtése' : 'API beállítás'}
          </button>
        </form>
      </div>
    </div>
  );
}
