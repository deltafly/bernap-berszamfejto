'use client';

import { useEffect, useMemo, useState } from 'react';
import { CalendarRange, Plus } from 'lucide-react';
import { PageHeader, FilterBar } from '@/components/ui/page';
import { Button, Input, Select, Card, Badge, Empty, Spinner } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface ShiftAssignment {
  id: string;
  employee_id: string;
  employee_name?: string;
  shift_date: string;
  start_time: string;
  end_time: string;
  break_minutes: number;
  is_published: boolean;
  work_location_id: string | null;
  work_location_name?: string;
}

interface Employee { id: string; last_name: string; first_name: string; }
interface WorkLocation { id: string; name: string; }

const DAYS_HU = ['H', 'K', 'Sze', 'Cs', 'P', 'Szo', 'V'];
const MONTHS_HU = ['január', 'február', 'március', 'április', 'május', 'június',
                    'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

function startOfWeek(d: Date): Date {
  const dt = new Date(d);
  const day = dt.getDay() === 0 ? 6 : dt.getDay() - 1; // hétfő = 0
  dt.setDate(dt.getDate() - day);
  dt.setHours(0, 0, 0, 0);
  return dt;
}
function fmt(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export default function RotaPage() {
  const toast = useToast();
  const [weekStart, setWeekStart] = useState(startOfWeek(new Date()));
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [locations, setLocations] = useState<WorkLocation[]>([]);
  const [assignments, setAssignments] = useState<ShiftAssignment[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Partial<ShiftAssignment> | null>(null);
  const [saving, setSaving] = useState(false);

  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => {
    const d = new Date(weekStart);
    d.setDate(d.getDate() + i);
    return d;
  }), [weekStart]);

  const load = async () => {
    setLoading(true);
    try {
      const start = fmt(days[0]);
      const end = fmt(days[6]);
      const [r1, r2, r3] = await Promise.all([
        fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' }),
        fetch('/api/proxy/v1/work-locations', { cache: 'no-store' }),
        fetch(`/api/proxy/v1/rota?start=${start}&end=${end}`, { cache: 'no-store' }),
      ]);
      if (r1.ok) setEmployees(asItems<Employee>(await r1.json()));
      if (r2.ok) setLocations(asItems<WorkLocation>(await r2.json()));
      if (r3.ok) setAssignments(asItems<ShiftAssignment>(await r3.json()));
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [weekStart]);

  const onSave = async () => {
    if (!editing) return;
    setSaving(true);
    try {
      const isNew = !editing.id;
      const url = isNew ? '/api/proxy/v1/rota' : `/api/proxy/v1/rota/${editing.id}`;
      const res = await fetch(url, {
        method: isNew ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(editing),
      });
      if (res.ok) {
        toast.success(isNew ? 'Műszak hozzáadva' : 'Műszak módosítva');
        setEditing(null);
        load();
      } else { toast.error('Sikertelen'); }
    } finally { setSaving(false); }
  };

  const onPublish = async () => {
    const res = await fetch('/api/proxy/v1/rota/publish', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ start: fmt(days[0]), end: fmt(days[6]) }),
    });
    if (res.ok) { toast.success('Beosztás publikálva'); load(); }
    else toast.error('Sikertelen');
  };

  // Group by employee × day
  const matrix = useMemo(() => {
    const m: Record<string, Record<string, ShiftAssignment[]>> = {};
    employees.forEach(e => {
      m[e.id] = {};
      days.forEach(d => { m[e.id][fmt(d)] = []; });
    });
    assignments.forEach(a => {
      if (m[a.employee_id]) {
        const k = a.shift_date.slice(0, 10);
        if (m[a.employee_id][k]) m[a.employee_id][k].push(a);
      }
    });
    return m;
  }, [employees, assignments, days]);

  return (
    <div>
      <PageHeader
        breadcrumb="MUNKAHELY & BEOSZTÁS"
        title="Beosztás (rota)"
        description="Heti műszak-tervezés. A publikált műszakot a dolgozó látja a mobile-app-ban."
        actions={<Button variant="primary" onClick={onPublish}>Hét publikálása</Button>}
      />

      <FilterBar>
        <Button variant="ghost" onClick={() => {
          const d = new Date(weekStart); d.setDate(d.getDate() - 7); setWeekStart(d);
        }}>← Előző hét</Button>
        <div className="px-4 font-medium">
          {weekStart.getFullYear()}. {MONTHS_HU[weekStart.getMonth()]} {weekStart.getDate()}.
          – {days[6].getDate()}. ({days[0].toLocaleDateString('hu-HU')} - {days[6].toLocaleDateString('hu-HU')})
        </div>
        <Button variant="ghost" onClick={() => {
          const d = new Date(weekStart); d.setDate(d.getDate() + 7); setWeekStart(d);
        }}>Következő hét →</Button>
        <Button variant="ghost" onClick={() => setWeekStart(startOfWeek(new Date()))}>Mai hét</Button>
      </FilterBar>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : employees.length === 0 ? (
        <Empty title="Nincs dolgozó" description="A beosztás-tervezéshez először dolgozókat kell felvenni." />
      ) : (
        <div className="bg-bg-card border border-border rounded-lg overflow-hidden">
          <table className="w-full table-fixed">
            <thead>
              <tr className="border-b border-border bg-bg-elevated">
                <th className="px-3 py-2 text-xs eyebrow text-left w-48">Dolgozó</th>
                {days.map((d, i) => (
                  <th key={i} className="px-2 py-2 text-xs font-semibold text-center">
                    <div className="text-text-tertiary">{DAYS_HU[i]}</div>
                    <div className="text-text-primary">{d.getDate()}.</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {employees.map(emp => (
                <tr key={emp.id} className="border-b border-border/50 last:border-b-0">
                  <td className="px-3 py-2 text-sm font-medium">{emp.last_name} {emp.first_name}</td>
                  {days.map((d, i) => {
                    const k = fmt(d);
                    const items = matrix[emp.id]?.[k] ?? [];
                    return (
                      <td key={i} className="px-1 py-1 align-top border-l border-border/30">
                        {items.map(it => (
                          <button
                            key={it.id}
                            onClick={() => setEditing(it)}
                            className={`w-full mb-1 px-1.5 py-1 text-xs rounded font-mono ${
                              it.is_published ? 'bg-accent/15 text-accent' : 'bg-warning/15 text-warning'
                            } hover:bg-accent/25 transition text-left`}
                          >
                            {it.start_time.slice(0, 5)}-{it.end_time.slice(0, 5)}
                          </button>
                        ))}
                        <button
                          onClick={() => setEditing({ employee_id: emp.id, shift_date: k, start_time: '08:00', end_time: '16:00', break_minutes: 30 })}
                          className="w-full px-1 py-0.5 text-xs text-text-tertiary border border-dashed border-border rounded hover:border-accent hover:text-accent transition"
                        >
                          +
                        </button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        title={editing?.id ? 'Műszak szerkesztése' : 'Új műszak'}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setEditing(null)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={onSave} loading={saving}>Mentés</Button>
          </>
        }
      >
        {editing && (
          <div className="space-y-4">
            <Select
              label="Dolgozó *"
              value={editing.employee_id ?? ''}
              onChange={(e) => setEditing({ ...editing, employee_id: e.target.value })}
              options={[{ value: '', label: '—' }, ...employees.map(emp => ({
                value: emp.id, label: `${emp.last_name} ${emp.first_name}`,
              }))]}
            />
            <div className="grid grid-cols-3 gap-3">
              <Input label="Dátum *" type="date" value={editing.shift_date ?? ''}
                     onChange={(e) => setEditing({ ...editing, shift_date: e.target.value })} />
              <Input label="Kezdés *" type="time" value={editing.start_time ?? ''}
                     onChange={(e) => setEditing({ ...editing, start_time: e.target.value })} />
              <Input label="Vég *" type="time" value={editing.end_time ?? ''}
                     onChange={(e) => setEditing({ ...editing, end_time: e.target.value })} />
            </div>
            <Input label="Szünet (perc)" type="number" value={editing.break_minutes ?? 30}
                   onChange={(e) => setEditing({ ...editing, break_minutes: Number(e.target.value) })} />
            <Select
              label="Munkahely (geofence)"
              value={editing.work_location_id ?? ''}
              onChange={(e) => setEditing({ ...editing, work_location_id: e.target.value || null })}
              options={[{ value: '', label: '—' }, ...locations.map(l => ({ value: l.id, label: l.name }))]}
            />
          </div>
        )}
      </Modal>
    </div>
  );
}
