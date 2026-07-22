import { getToken } from '@/lib/auth';
import { apiServerFetch, TimeOffRequest } from '@/lib/api';
import { decideTimeOffAction } from './actions';
import { CalendarDays } from 'lucide-react';

export const dynamic = 'force-dynamic';

async function loadPending(): Promise<TimeOffRequest[]> {
  try {
    return await apiServerFetch<TimeOffRequest[]>('/v1/time-off-requests/pending', await getToken());
  } catch {
    return [];
  }
}

export default async function TimeOffPage() {
  const pending = await loadPending();

  return (
    <div className="px-8 py-6">
      <div className="flex items-center justify-between mb-8">
        <div>
          <div className="eyebrow mb-1">JÓVÁHAGYÁSI INBOX</div>
          <h1 className="text-3xl font-bold tracking-tight">Szabadság-kérvények</h1>
        </div>
        <div className="flex gap-2">
          <span className="pill pill-warning">{pending.length} VÁRAKOZIK</span>
        </div>
      </div>

      {pending.length === 0 ? (
        <div className="card p-12 text-center text-text-secondary">
          <CalendarDays size={32} className="mx-auto mb-3 text-text-tertiary" />
          <div className="font-medium">Nincs nyitott kérvény.</div>
          <div className="text-sm mt-1">Minden be van zárva.</div>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          {pending.map((req) => (
            <RequestCard key={req.id} request={req} />
          ))}
        </div>
      )}
    </div>
  );
}

function RequestCard({ request }: { request: TimeOffRequest }) {
  const days = request.working_days_count ?? 0;
  const start = new Date(request.start_date);
  const end = new Date(request.end_date);

  return (
    <div className="card p-5 flex items-center gap-6">
      <div className="flex-1">
        <div className="flex items-baseline gap-3 mb-1">
          <div className="font-semibold">Dolgozó #{request.employee_id.slice(0, 8)}</div>
          <span className="eyebrow">{days} MUNKANAP</span>
        </div>
        <div className="font-mono text-sm text-text-secondary">
          {start.toLocaleDateString('hu-HU')} → {end.toLocaleDateString('hu-HU')}
        </div>
        {request.decision_note && (
          <div className="text-sm text-text-secondary mt-2 italic">
            „{request.decision_note}"
          </div>
        )}
      </div>

      <div className="flex gap-2">
        <form action={decideTimeOffAction.bind(null, request.id, 'rejected')}>
          <button
            type="submit"
            className="px-4 py-2 rounded-lg border border-border hover:border-danger hover:text-danger text-sm font-semibold transition"
          >
            Elutasítás
          </button>
        </form>
        <form action={decideTimeOffAction.bind(null, request.id, 'approved')}>
          <button
            type="submit"
            className="px-4 py-2 rounded-lg bg-success hover:bg-success/80 text-white text-sm font-semibold transition"
          >
            Jóváhagyás
          </button>
        </form>
      </div>
    </div>
  );
}
