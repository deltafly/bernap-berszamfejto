'use client';

import { useEffect, useState } from 'react';
import { Gift, Plus, Pencil } from 'lucide-react';
import { PageHeader, DataTable, type Column } from '@/components/ui/page';
import { Button, Badge, Card, Empty, Spinner, Stat, Input, Select } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface CafeteriaElement {
  id: string;
  code: string;
  name: string;
  tax_category: 'tax_free' | 'fringe_benefit' | 'specified' | 'wage_income';
  yearly_limit_amount: string | null;
  monthly_limit_amount: string | null;
  is_active: boolean;
  legal_reference: string;
}

interface CafeteriaAllocation {
  id: string;
  employee_id: string;
  employee_name?: string;
  cafeteria_element_id: string;
  element_name?: string;
  tax_year: number;
  allocated_amount: string;
  used_amount: string;
}

interface Company { id: string; name: string; }

const TAX_CATEGORY_LABEL = {
  tax_free: { label: 'Adómentes', tone: 'success' as const },
  fringe_benefit: { label: 'Béren kívüli (28%)', tone: 'accent' as const },
  specified: { label: 'Egyes meghatározott (~33%)', tone: 'warning' as const },
  wage_income: { label: 'Munkajövedelem', tone: 'neutral' as const },
};

export default function CafeteriaPage() {
  const toast = useToast();
  const [elements, setElements] = useState<CafeteriaElement[]>([]);
  const [allocations, setAllocations] = useState<CafeteriaAllocation[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [employees, setEmployees] = useState<Array<{ id: string; last_name: string; first_name: string }>>([]);
  const [company, setCompany] = useState('');
  const [year, setYear] = useState(new Date().getFullYear());
  const [tab, setTab] = useState<'catalog' | 'allocations'>('catalog');
  const [loading, setLoading] = useState(true);
  const [editingAlloc, setEditingAlloc] = useState<Partial<CafeteriaAllocation> | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [cs, es, ems] = await Promise.all([
        fetch('/api/proxy/v1/companies', { cache: 'no-store' }).then(async r => r.ok ? asItems<Company>(await r.json()) : []),
        fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' }).then(async r => r.ok ? asItems<{ id: string; last_name: string; first_name: string }>(await r.json()) : []),
        company ? fetch(`/api/proxy/v1/cafeteria/elements?company_id=${company}`, { cache: 'no-store' }).then(async r => r.ok ? asItems<CafeteriaElement>(await r.json()) : []) : Promise.resolve([]),
      ]);
      setCompanies(cs);
      setEmployees(es);
      setElements(ems);
      if (!company && cs.length) setCompany(cs[0].id);
      // Allocations
      if (company) {
        const ar = await fetch(`/api/proxy/v1/cafeteria/allocations?company_id=${company}&year=${year}`, { cache: 'no-store' });
        if (ar.ok) setAllocations(asItems<CafeteriaAllocation>(await ar.json()));
      }
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [company, year]);

  const onBootstrap = async () => {
    setSaving(true);
    try {
      const res = await fetch('/api/proxy/v1/cafeteria/bootstrap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ company_id: company }),
      });
      if (res.ok) {
        const r = await res.json();
        toast.success('Katalógus feltöltve', `${r.inserted} alap-elem hozzáadva`);
        load();
      } else {
        toast.error('Bootstrap sikertelen');
      }
    } finally { setSaving(false); }
  };

  const onSaveAllocation = async () => {
    if (!editingAlloc) return;
    setSaving(true);
    try {
      const res = await fetch('/api/proxy/v1/cafeteria/allocations', {
        method: editingAlloc.id ? 'PATCH' : 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...editingAlloc, tax_year: year }),
      });
      if (res.ok) {
        toast.success('Allokáció mentve');
        setEditingAlloc(null);
        load();
      } else {
        toast.error('Mentés sikertelen');
      }
    } finally { setSaving(false); }
  };

  const elemCols: Column<CafeteriaElement>[] = [
    { key: 'name', header: 'Elem', cell: (e) => <strong>{e.name}</strong> },
    { key: 'code', header: 'Kód', cell: (e) => <span className="font-mono text-xs">{e.code}</span> },
    {
      key: 'cat', header: 'Kategória',
      cell: (e) => <Badge tone={TAX_CATEGORY_LABEL[e.tax_category].tone}>{TAX_CATEGORY_LABEL[e.tax_category].label}</Badge>,
    },
    { key: 'yl', header: 'Éves keret', align: 'right',
      cell: (e) => e.yearly_limit_amount ? <span className="font-mono">{Number(e.yearly_limit_amount).toLocaleString('hu-HU')} Ft</span> : '—' },
    { key: 'ml', header: 'Havi keret', align: 'right',
      cell: (e) => e.monthly_limit_amount ? <span className="font-mono">{Number(e.monthly_limit_amount).toLocaleString('hu-HU')} Ft</span> : '—' },
    { key: 'ref', header: 'Jogszabály', cell: (e) => <span className="text-xs text-text-tertiary">{e.legal_reference}</span> },
  ];

  const allocCols: Column<CafeteriaAllocation>[] = [
    { key: 'emp', header: 'Dolgozó', cell: (a) => a.employee_name ?? '—' },
    { key: 'el', header: 'Elem', cell: (a) => a.element_name ?? '—' },
    { key: 'al', header: 'Éves keret', align: 'right',
      cell: (a) => <span className="font-mono">{Number(a.allocated_amount).toLocaleString('hu-HU')} Ft</span> },
    { key: 'u', header: 'Felhasznált', align: 'right',
      cell: (a) => <span className="font-mono">{Number(a.used_amount).toLocaleString('hu-HU')} Ft</span> },
    { key: 'r', header: 'Maradék', align: 'right',
      cell: (a) => <span className="font-mono font-bold text-accent">
        {(Number(a.allocated_amount) - Number(a.used_amount)).toLocaleString('hu-HU')} Ft
      </span> },
    {
      key: 'a', header: '', align: 'right',
      cell: (a) => <button onClick={() => setEditingAlloc(a)} className="p-1 hover:text-accent"><Pencil size={14} /></button>,
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="BÉRSZÁMFEJTÉS"
        title="Cafeteria"
        description="Béren kívüli juttatások — Szja tv. 70-71. § szerint, 2026-os szabályozással."
        actions={
          tab === 'catalog' && elements.length === 0 ? (
            <Button variant="primary" icon={<Plus size={16} />} onClick={onBootstrap} loading={saving}>
              2026-os katalógus betöltése
            </Button>
          ) : tab === 'allocations' ? (
            <Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditingAlloc({ tax_year: year })}>
              Új allokáció
            </Button>
          ) : null
        }
      />

      <div className="flex gap-4 mb-4">
        <Select
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          options={[{ value: '', label: '—' }, ...companies.map(c => ({ value: c.id, label: c.name }))]}
          className="min-w-[14rem]"
        />
        <Select
          value={String(year)}
          onChange={(e) => setYear(Number(e.target.value))}
          options={[2024, 2025, 2026, 2027].map(y => ({ value: String(y), label: String(y) }))}
        />
      </div>

      <div className="flex gap-2 mb-4 border-b border-border">
        {[
          { k: 'catalog', l: 'Katalógus' },
          { k: 'allocations', l: 'Allokációk' },
        ].map(t => (
          <button
            key={t.k}
            onClick={() => setTab(t.k as 'catalog' | 'allocations')}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition ${
              tab === t.k ? 'border-accent text-accent' : 'border-transparent text-text-secondary hover:text-text-primary'
            }`}
          >
            {t.l}
          </button>
        ))}
      </div>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : tab === 'catalog' ? (
        elements.length === 0 ? (
          <Empty title="Nincs cafeteria-katalógus"
                 description="Tölts be egy alap-katalógust a 2026-os kerettel és kategóriákkal."
                 action={<Button variant="primary" onClick={onBootstrap} loading={saving}>Katalógus betöltése</Button>} />
        ) : (
          <DataTable columns={elemCols} rows={elements} rowKey={(e) => e.id} />
        )
      ) : (
        allocations.length === 0 ? (
          <Empty title="Még nincs allokáció ebben az évben"
                 description="Vegyél fel allokációkat a dolgozóknak: ki melyik cafeteria-elemet, mennyit kap."
                 action={<Button variant="primary" onClick={() => setEditingAlloc({ tax_year: year })}>Új allokáció</Button>} />
        ) : (
          <DataTable columns={allocCols} rows={allocations} rowKey={(a) => a.id} />
        )
      )}

      <Modal
        open={!!editingAlloc}
        onClose={() => setEditingAlloc(null)}
        title={editingAlloc?.id ? 'Allokáció szerkesztése' : 'Új cafeteria-allokáció'}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setEditingAlloc(null)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={onSaveAllocation} loading={saving}>Mentés</Button>
          </>
        }
      >
        {editingAlloc && (
          <div className="space-y-4">
            <Select
              label="Dolgozó *"
              value={editingAlloc.employee_id ?? ''}
              onChange={(e) => setEditingAlloc({ ...editingAlloc, employee_id: e.target.value })}
              options={[{ value: '', label: '—' }, ...employees.map(emp => ({
                value: emp.id, label: `${emp.last_name} ${emp.first_name}`,
              }))]}
            />
            <Select
              label="Cafeteria-elem *"
              value={editingAlloc.cafeteria_element_id ?? ''}
              onChange={(e) => setEditingAlloc({ ...editingAlloc, cafeteria_element_id: e.target.value })}
              options={[{ value: '', label: '—' }, ...elements.map(el => ({
                value: el.id, label: el.name,
              }))]}
            />
            <Input
              label="Éves keret (Ft) *"
              type="number"
              value={editingAlloc.allocated_amount ?? ''}
              onChange={(e) => setEditingAlloc({ ...editingAlloc, allocated_amount: e.target.value })}
              placeholder="450000"
            />
            <Input
              label="Adóév"
              type="number"
              value={editingAlloc.tax_year ?? year}
              onChange={(e) => setEditingAlloc({ ...editingAlloc, tax_year: Number(e.target.value) })}
            />
          </div>
        )}
      </Modal>
    </div>
  );
}
