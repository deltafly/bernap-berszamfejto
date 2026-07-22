import { getToken } from '@/lib/auth';
import { apiServerFetch, ClockedInRow, TimeOffRequest } from '@/lib/api';
import { ArrowDown, ArrowUp, Clock, AlertTriangle } from 'lucide-react';

async function loadData() {
  const token = await getToken();
  const [clockedIn, pendingTimeOff] = await Promise.allSettled([
    apiServerFetch<ClockedInRow[]>('/v1/time-entries/currently-clocked-in', token),
    apiServerFetch<TimeOffRequest[]>('/v1/time-off-requests/pending', token),
  ]);

  return {
    clockedIn: clockedIn.status === 'fulfilled' ? clockedIn.value : [],
    pendingTimeOff: pendingTimeOff.status === 'fulfilled' ? pendingTimeOff.value : [],
    backendDown: clockedIn.status === 'rejected',
  };
}

export const dynamic = 'force-dynamic';

export default async function DashboardPage() {
  const { clockedIn, pendingTimeOff, backendDown } = await loadData();

  const now = new Date();
  const fmtTime = new Intl.DateTimeFormat('hu-HU', { hour: '2-digit', minute: '2-digit' });
  const fmtDate = new Intl.DateTimeFormat('hu-HU', { weekday: 'long', month: 'long', day: 'numeric' });

  return (
    <div className="px-8 py-6">
      <div className="flex items-baseline justify-between mb-8">
        <div>
          <div className="eyebrow mb-1">{fmtDate.format(now).toUpperCase()}</div>
          <h1 className="text-3xl font-bold tracking-tight">Áttekintés</h1>
        </div>
        <div className="font-mono text-2xl font-bold tabular-nums">{fmtTime.format(now)}</div>
      </div>

      {backendDown && (
        <div className="mb-6 px-4 py-3 rounded-lg bg-danger/10 border border-danger/30 text-danger flex items-center gap-2">
          <AlertTriangle size={16} />
          <span className="font-mono text-sm">A backend (FastAPI) nem elérhető. Indítsd el a `make run`-t az api/ mappában.</span>
        </div>
      )}

      {/* KPI sor */}
      <div className="grid grid-cols-4 gap-4 mb-8">
        <KpiCard
          label="Most bent"
          value={clockedIn.length}
          unit="fő"
          accent="success"
          live
        />
        <KpiCard
          label="Jóváhagyásra vár"
          value={pendingTimeOff.length}
          unit="kérvény"
          accent={pendingTimeOff.length > 0 ? 'warning' : undefined}
        />
        <KpiCard
          label="Mai bélyegzések"
          value="—"
          unit=""
        />
        <KpiCard
          label="Hiányzó kicsekkolás"
          value="—"
          unit="dolgozó"
        />
      </div>

      {/* Két oszlop: bal — Ki van bent, jobb — Pending time-off */}
      <div className="grid grid-cols-3 gap-6">
        <div className="col-span-2 card overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="pulse-dot" />
              <h2 className="font-semibold">Ki van bent most?</h2>
              <span className="text-text-tertiary text-sm">{clockedIn.length} fő</span>
            </div>
            <span className="eyebrow">REAL-TIME</span>
          </div>

          {clockedIn.length === 0 ? (
            <div className="p-12 text-center text-text-secondary">
              <Clock size={32} className="mx-auto mb-3 text-text-tertiary" />
              <div>Jelenleg senki nincs becsekkolva.</div>
            </div>
          ) : (
            <div className="divide-y divide-border">
              {clockedIn.map((row) => (
                <div key={row.employee_id} className="px-5 py-3 flex items-center justify-between hover:bg-bg-hover transition">
                  <div className="flex items-center gap-3">
                    <span className="pulse-dot" />
                    <div>
                      <div className="font-medium">{row.full_name}</div>
                      <div className="text-xs font-mono text-text-tertiary">
                        becsekkolt: {new Date(row.last_clock_at).toLocaleTimeString('hu-HU', { hour: '2-digit', minute: '2-digit' })}
                      </div>
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="font-mono text-sm tabular-nums">
                      {Math.round((Date.now() - new Date(row.last_clock_at).getTime()) / 60000)}p
                    </div>
                    <div className="eyebrow text-success">BENT</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card overflow-hidden">
          <div className="px-5 py-4 border-b border-border flex items-center justify-between">
            <h2 className="font-semibold">Szabadság-kérvények</h2>
            <span className="eyebrow">{pendingTimeOff.length} VÁRAKOZIK</span>
          </div>

          {pendingTimeOff.length === 0 ? (
            <div className="p-8 text-center text-text-secondary text-sm">
              Nincs nyitott kérvény.
            </div>
          ) : (
            <div className="divide-y divide-border">
              {pendingTimeOff.slice(0, 5).map((req) => (
                <div key={req.id} className="px-5 py-3">
                  <div className="font-medium text-sm mb-1">Dolgozó #{req.employee_id.slice(0, 8)}</div>
                  <div className="font-mono text-xs text-text-tertiary">
                    {req.start_date} → {req.end_date} · {req.working_days_count ?? '?'} munkanap
                  </div>
                </div>
              ))}
              {pendingTimeOff.length > 5 && (
                <div className="px-5 py-3 text-center">
                  <a href="/dashboard/time-off" className="text-accent text-sm hover:text-accent-hover">
                    Mind a {pendingTimeOff.length} →
                  </a>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function KpiCard({
  label,
  value,
  unit,
  accent,
  hint,
  live,
}: {
  label: string;
  value: number | string;
  unit: string;
  accent?: 'success' | 'warning';
  hint?: string;
  live?: boolean;
}) {
  return (
    <div className="card p-5 relative">
      {live && (
        <span className="absolute top-3 right-3 pulse-dot" />
      )}
      <div className="eyebrow mb-3">{label}</div>
      <div className="flex items-baseline gap-1">
        <div className={`font-mono text-3xl font-bold tabular-nums ${accent === 'success' ? 'text-success' : accent === 'warning' ? 'text-warning' : ''}`}>
          {value}
        </div>
        <div className="text-text-tertiary text-sm">{unit}</div>
      </div>
      {hint && <div className="mt-2 text-[11px] text-text-tertiary font-mono">{hint}</div>}
    </div>
  );
}
