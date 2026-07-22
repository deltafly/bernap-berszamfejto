'use client';

import { useEffect, useState } from 'react';
import { Banknote, Plus } from 'lucide-react';
import { PageHeader, DataTable, type Column } from '@/components/ui/page';
import { Button, Input, Select, Card, Badge, Empty, Spinner, Stat } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface WageAdvance {
  id: string;
  employee_id: string;
  employee_name?: string;
  advance_amount: string;
  purpose: string | null;
  installment_count: number;
  monthly_installment: string;
  start_repayment_year: number;
  start_repayment_month: number;
  status: 'pending' | 'paid_out' | 'completed' | 'cancelled';
  total_repaid: string;
  remaining_balance: string;
  request_date: string;
}

interface Employee { id: string; last_name: string; first_name: string; }

const STATUS_TONE = {
  pending: 'warning' as const,
  paid_out: 'accent' as const,
  completed: 'success' as const,
  cancelled: 'neutral' as const,
};
const STATUS_LABEL = {
  pending: 'Függőben',
  paid_out: 'Visszafizetés alatt',
  completed: 'Teljesítve',
  cancelled: 'Visszamondva',
};

export default function WageAdvancePage() {
  const toast = useToast();
  const [rows, setRows] = useState<WageAdvance[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    employee_id: '', advance_amount: '',
    installment_count: 6,
    start_year: new Date().getFullYear(),
    start_month: new Date().getMonth() + 1,
    purpose: '',
  });

  const load = async () => {
    setLoading(true);
    try {
      const [r1, r2] = await Promise.all([
        fetch('/api/proxy/v1/wage-advance', { cache: 'no-store' }),
        fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' }),
      ]);
      if (r1.ok) setRows(asItems<WageAdvance>(await r1.json()));
      if (r2.ok) setEmployees(asItems<Employee>(await r2.json()));
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const onSave = async () => {
    if (!form.employee_id || !form.advance_amount) {
      toast.warning('Hiányzó adat'); return;
    }
    setSaving(true);
    try {
      const res = await fetch('/api/proxy/v1/wage-advance', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      if (res.ok) {
        toast.success('Bérelőleg-igénylés rögzítve');
        setCreating(false);
        load();
      } else {
        toast.error('Mentés sikertelen');
      }
    } finally { setSaving(false); }
  };

  const onMarkPaidOut = async (id: string) => {
    const res = await fetch(`/api/proxy/v1/wage-advance/${id}/pay-out`, { method: 'POST' });
    if (res.ok) { toast.success('Bérelőleg kifizetve'); load(); }
    else toast.error('Sikertelen');
  };

  const totals = rows.reduce((acc, r) => {
    if (r.status === 'paid_out') acc.outstanding += Number(r.remaining_balance);
    if (r.status === 'pending') acc.pending += Number(r.advance_amount);
    return acc;
  }, { outstanding: 0, pending: 0 });

  const cols: Column<WageAdvance>[] = [
    { key: 'emp', header: 'Dolgozó', cell: (r) => <strong>{r.employee_name ?? '—'}</strong> },
    { key: 'a', header: 'Igényelt', align: 'right',
      cell: (r) => <span className="font-mono">{Number(r.advance_amount).toLocaleString('hu-HU')} Ft</span> },
    { key: 'p', header: 'Cél', cell: (r) => <span className="text-xs text-text-secondary">{r.purpose ?? '—'}</span> },
    { key: 'i', header: 'Részlet', align: 'right',
      cell: (r) => <span className="font-mono text-xs">{r.installment_count} × {Number(r.monthly_installment).toLocaleString('hu-HU')} Ft</span> },
    { key: 'rem', header: 'Maradék', align: 'right',
      cell: (r) => <span className="font-mono">{Number(r.remaining_balance).toLocaleString('hu-HU')} Ft</span> },
    { key: 's', header: 'Státusz', cell: (r) => <Badge tone={STATUS_TONE[r.status]}>{STATUS_LABEL[r.status]}</Badge> },
    {
      key: 'a2', header: '', align: 'right',
      cell: (r) => r.status === 'pending' ? (
        <Button size="sm" variant="primary" onClick={() => onMarkPaidOut(r.id)}>Kifizetve</Button>
      ) : null,
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="BÉRSZÁMFEJTÉS"
        title="Bérelőlegek"
        description="Mt. 161. § szerinti bérelőlegek — automatikus visszafizetéssel havi részletekben."
        actions={<Button variant="primary" icon={<Plus size={16} />} onClick={() => setCreating(true)}>Új igénylés</Button>}
      />

      <div className="grid grid-cols-2 gap-3 mb-4">
        <Stat label="Még visszafizetendő" value={`${totals.outstanding.toLocaleString('hu-HU')} Ft`} tone="warning" />
        <Stat label="Függő igénylés" value={`${totals.pending.toLocaleString('hu-HU')} Ft`} />
      </div>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : rows.length === 0 ? (
        <Empty title="Nincs bérelőleg"
               description="Új bérelőleg-igénylést a + Új igénylés gombbal vehetsz fel."
               action={<Button variant="primary" onClick={() => setCreating(true)}>Új igénylés</Button>} />
      ) : (
        <DataTable columns={cols} rows={rows} rowKey={(r) => r.id} />
      )}

      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="Új bérelőleg-igénylés"
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setCreating(false)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={onSave} loading={saving}>Igénylés rögzítése</Button>
          </>
        }
      >
        <div className="space-y-4">
          <Select
            label="Dolgozó *"
            value={form.employee_id}
            onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
            options={[{ value: '', label: '—' }, ...employees.map(emp => ({
              value: emp.id, label: `${emp.last_name} ${emp.first_name}`,
            }))]}
          />
          <Input
            label="Bérelőleg összege (Ft) *"
            type="number"
            value={form.advance_amount}
            onChange={(e) => setForm({ ...form, advance_amount: e.target.value })}
            placeholder="180000"
          />
          <Input
            label="Cél"
            value={form.purpose}
            onChange={(e) => setForm({ ...form, purpose: e.target.value })}
            placeholder="Lakásfelújítás, iskoláztatás, stb."
          />
          <div className="grid grid-cols-3 gap-3">
            <Input label="Részletek száma" type="number" min={1} max={24}
                   value={form.installment_count}
                   onChange={(e) => setForm({ ...form, installment_count: Number(e.target.value) })} />
            <Input label="Kezdés éve" type="number"
                   value={form.start_year}
                   onChange={(e) => setForm({ ...form, start_year: Number(e.target.value) })} />
            <Input label="Kezdés hónapja" type="number" min={1} max={12}
                   value={form.start_month}
                   onChange={(e) => setForm({ ...form, start_month: Number(e.target.value) })} />
          </div>
          <div className="bg-bg-elevated border border-border rounded p-3 text-xs text-text-secondary">
            <strong className="text-text-primary">Mt. 161. § (3) bek.:</strong> a bérelőleg-visszavonás
            havi maximum mértéke a nettó bér 33%-a. Ha a havi részlet meghaladná ezt, a rendszer
            automatikusan csonkolja és átviszi a következő hónapra.
          </div>
        </div>
      </Modal>
    </div>
  );
}
