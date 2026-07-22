/**
 * Fő képernyő — egyetlen óriási gomb, csekk-be vagy csekk-ki.
 *
 * Logika:
 *   1. Indításkor lekérjük a mai bélyegzéseket a /me/today-tól.
 *   2. Az utolsó bélyegzés iránya szerint mutatjuk a gombot:
 *      - utolsó: clock_out (vagy nincs bélyegzés) → CSEKKOLD BE (narancs)
 *      - utolsó: clock_in → CSEKKOLD KI (vörös)
 *   3. Tap-re: NFC/QR olvasás (vagy manual fallback), GPS, beküldés.
 *   4. Ha offline: queue-ba.
 *   5. Sikeres bélyegzés után frissítjük a listát.
 */
import { useEffect, useState, useCallback } from 'react';
import { StatusBar } from '../components/StatusBar';
import { BigButton } from '../components/BigButton';
import { getTodayEntries, getMe, TimeEntry, MeResponse, clearToken } from '../lib/api';
import { clockOrQueue, getPendingCount, syncPending, isOnline } from '../lib/offline';
import { tapFeedback, successFeedback, errorFeedback, getCurrentPosition } from '../lib/device';
import { scanQr } from '../lib/qr';
import { readNfcTag } from '../lib/nfc';

interface ClockPageProps {
  onLoggedOut: () => void;
  onOpenTimeOff: () => void;
}

type ClockMethod = 'auto' | 'qr' | 'nfc' | 'manual';

export function ClockPage({ onLoggedOut, onOpenTimeOff }: ClockPageProps) {
  const [entries, setEntries] = useState<TimeEntry[]>([]);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [pendingCount, setPendingCount] = useState(0);
  const [banner, setBanner] = useState<{ kind: 'info' | 'warning' | 'error'; text: string } | null>(null);
  const [method, setMethod] = useState<ClockMethod>('auto');

  const isClockedIn = entries.length > 0 && entries[0].direction === 'clock_in';

  const refresh = useCallback(async () => {
    try {
      // Párhuzamosan: ki vagyok és mai bélyegzéseim
      const [meData, list] = await Promise.all([
        me ? Promise.resolve(me) : getMe(),
        getTodayEntries(),
      ]);
      if (!me) setMe(meData);
      setEntries(list);
    } catch (err) {
      if (err instanceof Error && err.message.includes('401')) {
        await clearToken();
        onLoggedOut();
      }
    }
    setPendingCount(await getPendingCount());
  }, [onLoggedOut, me]);

  useEffect(() => {
    refresh().finally(() => setLoading(false));
  }, [refresh]);

  // Auto-sync 30 másodpercenként, ha van pending
  useEffect(() => {
    const t = setInterval(async () => {
      if ((await getPendingCount()) > 0 && (await isOnline())) {
        const r = await syncPending();
        if (r.sent > 0) {
          setBanner({ kind: 'info', text: `${r.sent} várakozó bélyegzés feltöltve.` });
          await refresh();
        }
      }
    }, 30000);
    return () => clearInterval(t);
  }, [refresh]);

  async function handleClock() {
    if (busy) return;
    setBusy(true);
    setBanner(null);
    await tapFeedback();

    try {
      // 1) Tag-olvasás
      let nfcUid: string | undefined;
      let qrSecret: string | undefined;
      let kind: 'mobile_nfc' | 'mobile_qr' | 'mobile_manual' = 'mobile_manual';

      if (method === 'nfc' || method === 'auto') {
        const tag = await readNfcTag();
        if (tag) {
          nfcUid = tag.uid;
          kind = 'mobile_nfc';
        } else if (method === 'nfc') {
          throw new Error('Nem sikerült NFC-tag-et olvasni');
        }
      }

      if (!nfcUid && (method === 'qr' || method === 'auto')) {
        const qr = await scanQr();
        if (qr) {
          qrSecret = qr;
          kind = 'mobile_qr';
        } else if (method === 'qr') {
          throw new Error('QR-kód olvasása megszakadt');
        }
      }

      // 2) GPS (best-effort, nem blokkoló)
      const pos = await getCurrentPosition();

      // 3) Beküldés vagy queue-ba
      const direction = isClockedIn ? 'clock_out' : 'clock_in';
      const result = await clockOrQueue({
        direction,
        kind,
        nfc_tag_uid: nfcUid,
        qr_secret: qrSecret,
        gps_lat: pos?.lat,
        gps_lng: pos?.lng,
        device_id: navigator.userAgent.slice(0, 80),
      });

      if (result.result === 'sent') {
        await successFeedback();
        setBanner({
          kind: 'info',
          text: direction === 'clock_in' ? 'Becsekkoltál.' : 'Kicsekkoltál. Szép munkát.',
        });
        await refresh();
      } else if (result.result === 'queued') {
        setBanner({
          kind: 'warning',
          text: 'Nincs net — bélyegzésed elmentve, később feltöltjük.',
        });
        setPendingCount((c) => c + 1);
      } else if (result.result === 'error') {
        await errorFeedback();
        setBanner({ kind: 'error', text: result.error ?? 'Hiba történt.' });
        if (result.error?.includes('Lejárt bejelentkezés')) {
          await clearToken();
          onLoggedOut();
        }
      }
    } catch (err) {
      await errorFeedback();
      setBanner({
        kind: 'error',
        text: err instanceof Error ? err.message : 'Hiba történt.',
      });
    } finally {
      setBusy(false);
    }
  }

  async function handleLogout() {
    await clearToken();
    onLoggedOut();
  }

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
      <StatusBar
        employeeName={me?.employee?.full_name ?? me?.display_name ?? '...'}
        companyName={me?.employee?.company_name ?? me?.tenant_name ?? ''}
        isClockedIn={isClockedIn}
        pendingCount={pendingCount}
      />

      <div className="screen-body">
        {banner && (
          <div className={`banner ${banner.kind}`}>{banner.text}</div>
        )}

        <BigButton
          variant={busy ? 'disabled' : isClockedIn ? 'out' : 'in'}
          verb={busy ? 'OLVASÁS...' : 'CSEKKOLD'}
          label={isClockedIn ? 'KI' : 'BE'}
          hint={
            method === 'auto'
              ? 'NFC + QR + manuális'
              : method === 'nfc'
              ? 'NFC tag az olvasóhoz'
              : method === 'qr'
              ? 'QR-kód a kamerához'
              : 'Manuális bélyegzés'
          }
          onClick={handleClock}
        />

        <div style={{ display: 'flex', gap: 8, marginTop: 16 }}>
          {(['auto', 'nfc', 'qr', 'manual'] as ClockMethod[]).map((m) => (
            <button
              key={m}
              className={`btn ghost`}
              style={{
                flex: 1,
                height: 40,
                fontSize: 12,
                fontFamily: 'var(--font-mono)',
                letterSpacing: '0.08em',
                textTransform: 'uppercase',
                borderColor: method === m ? 'var(--accent-in)' : 'var(--border)',
                color: method === m ? 'var(--accent-in)' : 'var(--text-secondary)',
              }}
              onClick={() => setMethod(m)}
            >
              {m === 'auto' ? 'Auto' : m === 'nfc' ? 'NFC' : m === 'qr' ? 'QR' : 'Kézi'}
            </button>
          ))}
        </div>

        {entries.length > 0 && (
          <>
            <div className="eyebrow" style={{ marginTop: 28, marginBottom: 8 }}>
              MA
            </div>
            <div className="entry-list">
              {entries.map((e) => {
                const t = new Date(e.recorded_at);
                const hh = t.getHours().toString().padStart(2, '0');
                const mm = t.getMinutes().toString().padStart(2, '0');
                return (
                  <div key={e.id} className="entry-row">
                    <span className="time">{hh}:{mm}</span>
                    <span className={`meta ${e.direction === 'clock_in' ? 'dir-in' : 'dir-out'}`}>
                      {e.direction === 'clock_in' ? '→ BE' : 'KI →'}
                      <span style={{ marginLeft: 12, opacity: 0.5 }}>
                        {e.kind.replace('mobile_', '')}
                      </span>
                    </span>
                  </div>
                );
              })}
            </div>
          </>
        )}
      </div>

      <div className="screen-footer" style={{ display: 'flex', gap: 8 }}>
        <button
          className="btn ghost"
          style={{ flex: 1, height: 40, fontSize: 13 }}
          onClick={onOpenTimeOff}
        >
          Szabadság
        </button>
        <button
          className="btn ghost"
          style={{ flex: 1, height: 40, fontSize: 13 }}
          onClick={handleLogout}
        >
          Kijelentkezés
        </button>
      </div>
    </div>
  );
}
