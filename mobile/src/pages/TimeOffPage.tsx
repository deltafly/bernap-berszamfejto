/**
 * Szabadság-igénylő oldal (dolgozói önkiszolgálás).
 *
 * Flow:
 *   1. Betöltjük a szabadság-típusokat (dropdown) + a saját eddigi kérvényeket.
 *   2. A dolgozó kiválaszt egy típust + kezdő/vég dátumot + opcionális megjegyzést.
 *   3. Beküldés → POST /time-off-requests → 'submitted' állapot; a lista frissül.
 *
 * A kérvény nem idő-kritikus (a bélyegzéssel ellentétben), ezért NINCS offline
 * queue — offline esetben érthető hibaüzenetet adunk, a bélyegzés marad a queue-s.
 */
import { useEffect, useState, useCallback } from 'react';
import {
  getTimeOffTypes,
  getMyTimeOffRequests,
  submitTimeOffRequest,
  TimeOffType,
  TimeOffRequestMine,
  TimeOffState,
  ApiError,
  clearToken,
} from '../lib/api';
import { isOnline } from '../lib/offline';
import { successFeedback, errorFeedback, tapFeedback } from '../lib/device';

interface TimeOffPageProps {
  onBack: () => void;
  onLoggedOut: () => void;
}

const STATE_LABEL: Record<TimeOffState, string> = {
  draft: 'Piszkozat',
  submitted: 'Beadva',
  approved: 'Jóváhagyva',
  rejected: 'Elutasítva',
  cancelled: 'Visszavonva',
  cancellation_requested: 'Visszavonás alatt',
};

// A státusz-badge banner-színe (a meglévő banner-osztályokat használjuk).
function stateKind(state: TimeOffState): 'info' | 'warning' | 'error' {
  if (state === 'approved') return 'info';
  if (state === 'rejected' || state === 'cancelled') return 'error';
  return 'warning';
}

function todayIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = (d.getMonth() + 1).toString().padStart(2, '0');
  const day = d.getDate().toString().padStart(2, '0');
  return `${y}-${m}-${day}`;
}

export function TimeOffPage({ onBack, onLoggedOut }: TimeOffPageProps) {
  const [types, setTypes] = useState<TimeOffType[]>([]);
  const [mine, setMine] = useState<TimeOffRequestMine[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ kind: 'info' | 'warning' | 'error'; text: string } | null>(null);

  const [typeId, setTypeId] = useState('');
  const [startDate, setStartDate] = useState(todayIso());
  const [endDate, setEndDate] = useState(todayIso());
  const [note, setNote] = useState('');

  const handleUnauthed = useCallback(async () => {
    await clearToken();
    onLoggedOut();
  }, [onLoggedOut]);

  // Csak a saját kérvények frissítése (beadás után) — NEM tölti újra a statikus
  // típus-katalógust, és hiba esetén NEM írja felül a bannert (pl. a sikeres
  // beadás visszajelzését), csak 401-nél léptet ki.
  const refreshMine = useCallback(async () => {
    try {
      setMine(await getMyTimeOffRequests());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) await handleUnauthed();
    }
  }, [handleUnauthed]);

  const load = useCallback(async () => {
    // A típus-katalógus és a saját kérvények FÜGGETLENÜL töltődnek: az egyik
    // hibája ne blokkolja a másikat.
    try {
      const t = await getTimeOffTypes();
      setTypes(t);
      if (t.length > 0) setTypeId((prev) => prev || t[0].id);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await handleUnauthed();
        return;
      }
      // a típus-hiba nem blokkolja a saját-kérvények betöltését
    }
    try {
      setMine(await getMyTimeOffRequests());
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await handleUnauthed();
        return;
      }
      // Nem-dolgozó (manager/HR/admin) fiók: a /mine 403/404 → érthető üzenet,
      // nem "beragadt" hibabanner.
      if (err instanceof ApiError && (err.status === 403 || err.status === 404)) {
        setBanner({ kind: 'info', text: 'Ez a funkció a dolgozói fiókokhoz érhető el.' });
        return;
      }
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Nem sikerült betölteni az adatokat.',
      });
    }
  }, [handleUnauthed]);

  useEffect(() => {
    load().finally(() => setLoading(false));
  }, [load]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBanner(null);

    if (!typeId) {
      setBanner({ kind: 'error', text: 'Válassz szabadság-típust.' });
      return;
    }
    if (endDate < startDate) {
      setBanner({ kind: 'error', text: 'A vége nem lehet a kezdetnél korábbi.' });
      return;
    }
    if (startDate < todayIso()) {
      setBanner({ kind: 'error', text: 'A kezdet dátuma nem lehet a múltban.' });
      return;
    }
    if (!(await isOnline())) {
      setBanner({
        kind: 'warning',
        text: 'Nincs internet — a kérvény beadásához kapcsolat kell. Próbáld újra később.',
      });
      return;
    }

    setBusy(true);
    await tapFeedback();
    try {
      await submitTimeOffRequest({
        time_off_type_id: typeId,
        start_date: startDate,
        end_date: endDate,
        decision_note: note.trim() || undefined,
      });
      await successFeedback();
      setBanner({ kind: 'info', text: 'Kérvény beadva. A vezető jóváhagyására vár.' });
      setNote('');
      await refreshMine();
    } catch (err) {
      await errorFeedback();
      if (err instanceof ApiError && err.status === 401) {
        await handleUnauthed();
        return;
      }
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Nem sikerült beadni a kérvényt.',
      });
    } finally {
      setBusy(false);
    }
  }

  const selectedType = types.find((t) => t.id === typeId);

  if (loading) {
    return (
      <div className="screen">
        <div className="screen-body" style={{ justifyContent: 'center', alignItems: 'center' }}>
          <div className="eyebrow">BETÖLTÉS...</div>
        </div>
      </div>
    );
  }

  return (
    <div className="screen">
      <div className="screen-header" style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
        <button
          className="btn ghost"
          style={{ width: 44, height: 40, fontSize: 18, padding: 0 }}
          onClick={onBack}
          aria-label="Vissza"
        >
          ←
        </button>
        <div className="eyebrow">SZABADSÁG-IGÉNYLÉS</div>
      </div>

      <div className="screen-body" style={{ overflowY: 'auto' }}>
        {banner && <div className={`banner ${banner.kind}`}>{banner.text}</div>}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="field">
            <label className="field-label" htmlFor="type">Típus</label>
            <select
              id="type"
              className="input"
              style={{ textAlign: 'left', paddingLeft: 16 }}
              value={typeId}
              onChange={(e) => setTypeId(e.target.value)}
              disabled={busy || types.length === 0}
            >
              {types.length === 0 && <option value="">Nincs elérhető típus</option>}
              {types.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
            {selectedType?.requires_doctor_note && (
              <div className="caption" style={{ marginTop: 6 }}>
                Ehhez orvosi igazolás szükséges.
              </div>
            )}
          </div>

          <div style={{ display: 'flex', gap: 12 }}>
            <div className="field" style={{ flex: 1 }}>
              <label className="field-label" htmlFor="start">Kezdet</label>
              <input
                id="start"
                className="input mono"
                style={{ textAlign: 'left', paddingLeft: 16, fontSize: 15 }}
                type="date"
                min={todayIso()}
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value);
                  if (endDate < e.target.value) setEndDate(e.target.value);
                }}
                disabled={busy}
                required
              />
            </div>
            <div className="field" style={{ flex: 1 }}>
              <label className="field-label" htmlFor="end">Vége</label>
              <input
                id="end"
                className="input mono"
                style={{ textAlign: 'left', paddingLeft: 16, fontSize: 15 }}
                type="date"
                value={endDate}
                min={startDate}
                onChange={(e) => setEndDate(e.target.value)}
                disabled={busy}
                required
              />
            </div>
          </div>

          <div className="field">
            <label className="field-label" htmlFor="note">Megjegyzés (nem kötelező)</label>
            <input
              id="note"
              className="input"
              style={{ textAlign: 'left', paddingLeft: 16 }}
              type="text"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="pl. családi program"
              maxLength={500}
              disabled={busy}
            />
          </div>

          <button type="submit" className="btn" disabled={busy || types.length === 0}>
            {busy ? 'Beadás...' : 'Kérvény beadása'}
          </button>
        </form>

        <div className="eyebrow" style={{ marginTop: 28, marginBottom: 8 }}>
          KÉRVÉNYEIM
        </div>
        {mine.length === 0 ? (
          <div className="caption">Még nincs beadott kérvényed.</div>
        ) : (
          <div className="entry-list">
            {mine.map((r) => (
              <div key={r.id} className="entry-row" style={{ alignItems: 'flex-start' }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  <span style={{ color: 'var(--text-primary)', fontSize: 15 }}>{r.type_name}</span>
                  <span className="mono" style={{ fontSize: 13, color: 'var(--text-secondary)' }}>
                    {r.start_date} → {r.end_date}
                    {r.working_days_count ? ` · ${r.working_days_count} nap` : ''}
                  </span>
                </div>
                <span
                  className={`banner ${stateKind(r.state)}`}
                  style={{ margin: 0, padding: '4px 10px', fontSize: 12, whiteSpace: 'nowrap' }}
                >
                  {STATE_LABEL[r.state]}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
