'use client';

import { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { Plus, Search, Pencil, Trash2, Upload } from 'lucide-react';
import { PageHeader, DataTable, FilterBar, type Column } from '@/components/ui/page';
import { Button, Input, Select, Card, Badge, Empty, Spinner, Checkbox } from '@/components/ui/primitives';
import { Modal, Confirm } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';
import { formatTajNumber, formatTaxIdentifier, formatHungarianBankAccount } from '@/lib/validation';

interface Employee {
  id: string;
  company_id: string;
  personnel_number?: string;
  last_name: string;
  first_name: string;
  email?: string;
  phone_e164?: string;
  birth_date?: string;
  birth_place?: string;
  mother_name?: string;
  tax_id?: string;
  taj?: string;
  address_postal_code?: string;
  address_city?: string;
  address_street_name?: string;
  address_house_number?: string;
  bank_account_number?: string;
  is_active: boolean;
  created_at: string;
}

interface Company { id: string; name: string; }

const empty: Partial<Employee> = {
  last_name: '', first_name: '', personnel_number: '',
  email: '', phone_e164: '',
  birth_date: '', birth_place: '', mother_name: '',
  tax_id: '', taj: '',
  address_postal_code: '', address_city: '', address_street_name: '', address_house_number: '',
  bank_account_number: '',
};

export default function EmployeesPage() {
  const toast = useToast();
  const [rows, setRows] = useState<Employee[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Partial<Employee> | null>(null);
  const [confirming, setConfirming] = useState<Employee | null>(null);
  const [saving, setSaving] = useState(false);
  const [search, setSearch] = useState('');
  const [filterActive, setFilterActive] = useState<'all' | 'active' | 'inactive'>('all');

  const load = async () => {
    setLoading(true);
    try {
      const [er, cr] = await Promise.all([
        fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' }),
        fetch('/api/proxy/v1/companies', { cache: 'no-store' }),
      ]);
      if (er.ok) setRows(asItems<Employee>(await er.json()));
      if (cr.ok) setCompanies(asItems<Company>(await cr.json()));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  const filtered = useMemo(() => rows.filter(r => {
    if (filterActive === 'active' && !r.is_active) return false;
    if (filterActive === 'inactive' && r.is_active) return false;
    if (!search) return true;
    const s = search.toLowerCase();
    return r.last_name.toLowerCase().includes(s) ||
           r.first_name.toLowerCase().includes(s) ||
           (r.personnel_number ?? '').toLowerCase().includes(s) ||
           (r.email ?? '').toLowerCase().includes(s);
  }), [rows, search, filterActive]);

  const onSave = async () => {
    if (!editing || !editing.last_name || !editing.first_name) {
      toast.warning('Kötelező mezők hiányoznak', 'Vezetéknév és keresztnév szükséges');
      return;
    }
    setSaving(true);
    try {
      const isNew = !editing.id;
      const url = isNew ? '/api/proxy/v1/employees' : `/api/proxy/v1/employees/${editing.id}`;
      const res = await fetch(url, {
        method: isNew ? 'POST' : 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(editing),
      });
      if (res.ok) {
        toast.success(isNew ? 'Dolgozó felvéve' : 'Dolgozó módosítva');
        setEditing(null);
        load();
      } else {
        const e = await res.json().catch(() => ({}));
        toast.error('Mentés sikertelen', e.detail || `HTTP ${res.status}`);
      }
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async () => {
    if (!confirming) return;
    setSaving(true);
    try {
      const res = await fetch(`/api/proxy/v1/employees/${confirming.id}`, { method: 'DELETE' });
      if (res.ok) {
        toast.success('Dolgozó törölve');
        setConfirming(null);
        load();
      } else {
        toast.error('Törlés sikertelen');
      }
    } finally { setSaving(false); }
  };

  const cols: Column<Employee>[] = [
    {
      key: 'name', header: 'Név', cell: (e) => (
        <Link href={`/dashboard/employees/${e.id}`} className="font-medium hover:text-accent">
          {e.last_name} {e.first_name}
        </Link>
      ),
    },
    { key: 'pn', header: 'Törzsszám', cell: (e) => <span className="font-mono text-xs">{e.personnel_number ?? '—'}</span> },
    { key: 'email', header: 'Email', cell: (e) => <span className="text-text-secondary text-xs">{e.email ?? '—'}</span> },
    { key: 'phone', header: 'Telefon', cell: (e) => <span className="font-mono text-xs">{e.phone_e164 ?? '—'}</span> },
    { key: 'st', header: 'Státusz', cell: (e) => e.is_active ? <Badge tone="success">aktív</Badge> : <Badge tone="neutral">inaktív</Badge> },
    {
      key: 'actions', header: '', align: 'right', cell: (e) => (
        <div className="flex items-center justify-end gap-1">
          <button onClick={() => setEditing(e)} className="p-1 text-text-tertiary hover:text-accent rounded"><Pencil size={14} /></button>
          <button onClick={() => setConfirming(e)} className="p-1 text-text-tertiary hover:text-danger rounded"><Trash2 size={14} /></button>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="MUNKAÜGY"
        title={`Dolgozók (${filtered.length})`}
        description="A tenant összes munkavállalója. Kattints egy névre a részletekért."
        actions={
          <div className="flex items-center gap-2">
            <Link href="/dashboard/employees/import">
              <Button variant="secondary" icon={<Upload size={16} />}>
                Excel-import
              </Button>
            </Link>
            <Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditing({ ...empty, company_id: companies[0]?.id })}>
              Új dolgozó
            </Button>
          </div>
        }
      />

      <FilterBar>
        <div className="flex items-center gap-2 flex-1">
          <Search size={16} className="text-text-tertiary" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Keresés név, törzsszám, email..."
            className="bg-transparent outline-none flex-1 text-sm placeholder:text-text-tertiary"
          />
        </div>
        <Select
          value={filterActive}
          onChange={(e) => setFilterActive(e.target.value as 'all' | 'active' | 'inactive')}
          options={[
            { value: 'all', label: 'Mind' },
            { value: 'active', label: 'Csak aktív' },
            { value: 'inactive', label: 'Csak inaktív' },
          ]}
        />
      </FilterBar>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : filtered.length === 0 ? (
        <Empty title="Nincs találat" description={search ? `A keresési feltételnek nem felel meg semmi.` : 'Még nincs dolgozó.'} />
      ) : (
        <DataTable columns={cols} rows={filtered} rowKey={(r) => r.id} />
      )}

      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        title={editing?.id ? 'Dolgozó szerkesztése' : 'Új dolgozó felvétele'}
        size="xl"
        footer={
          <>
            <Button variant="ghost" onClick={() => setEditing(null)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={onSave} loading={saving}>Mentés</Button>
          </>
        }
      >
        {editing && (
          <div className="space-y-6">
            <div>
              <h3 className="eyebrow mb-3">Cég és státusz</h3>
              <div className="grid grid-cols-2 gap-4">
                <Select
                  label="Cég *"
                  value={editing.company_id ?? ''}
                  onChange={(e) => setEditing({ ...editing, company_id: e.target.value })}
                  options={[{ value: '', label: '—' }, ...companies.map(c => ({ value: c.id, label: c.name }))]}
                />
                <Input label="Törzsszám" value={editing.personnel_number ?? ''} onChange={(e) => setEditing({ ...editing, personnel_number: e.target.value })} placeholder="0001" />
              </div>
            </div>

            <div>
              <h3 className="eyebrow mb-3">Személyes adatok</h3>
              <div className="grid grid-cols-2 gap-4">
                <Input label="Vezetéknév *" value={editing.last_name ?? ''} onChange={(e) => setEditing({ ...editing, last_name: e.target.value })} />
                <Input label="Keresztnév *" value={editing.first_name ?? ''} onChange={(e) => setEditing({ ...editing, first_name: e.target.value })} />
                <Input label="Születési hely" value={editing.birth_place ?? ''} onChange={(e) => setEditing({ ...editing, birth_place: e.target.value })} />
                <Input label="Születési idő" type="date" value={editing.birth_date ?? ''} onChange={(e) => setEditing({ ...editing, birth_date: e.target.value })} />
                <Input label="Anyja neve" value={editing.mother_name ?? ''} onChange={(e) => setEditing({ ...editing, mother_name: e.target.value })} />
                <Input label="Email" type="email" value={editing.email ?? ''} onChange={(e) => setEditing({ ...editing, email: e.target.value })} />
                <Input label="Telefon" value={editing.phone_e164 ?? ''} onChange={(e) => setEditing({ ...editing, phone_e164: e.target.value })} placeholder="+36 30 123 4567" />
              </div>
            </div>

            <div>
              <h3 className="eyebrow mb-3">Hatósági azonosítók</h3>
              <div className="grid grid-cols-2 gap-4">
                <Input label="Adóazonosító jel (10 jegyű)" inputMode="numeric" value={editing.tax_id ?? ''} onChange={(e) => setEditing({ ...editing, tax_id: formatTaxIdentifier(e.target.value) })} placeholder="8123456789" />
                <Input label="TAJ-szám" inputMode="numeric" value={editing.taj ?? ''} onChange={(e) => setEditing({ ...editing, taj: formatTajNumber(e.target.value) })} placeholder="123-456-789" />
              </div>
            </div>

            <div>
              <h3 className="eyebrow mb-3">Lakcím</h3>
              <div className="grid grid-cols-4 gap-4">
                <Input label="Irányítószám" value={editing.address_postal_code ?? ''} onChange={(e) => setEditing({ ...editing, address_postal_code: e.target.value })} />
                <Input label="Város" value={editing.address_city ?? ''} onChange={(e) => setEditing({ ...editing, address_city: e.target.value })} />
                <Input label="Utca" value={editing.address_street_name ?? ''} onChange={(e) => setEditing({ ...editing, address_street_name: e.target.value })} />
                <Input label="Házszám" value={editing.address_house_number ?? ''} onChange={(e) => setEditing({ ...editing, address_house_number: e.target.value })} />
              </div>
            </div>

            <div>
              <h3 className="eyebrow mb-3">Banki</h3>
              <Input label="Bankszámlaszám (3×8)" inputMode="numeric" value={editing.bank_account_number ?? ''} onChange={(e) => setEditing({ ...editing, bank_account_number: formatHungarianBankAccount(e.target.value) })} placeholder="12345678-12345678-12345678" />
            </div>
          </div>
        )}
      </Modal>

      <Confirm
        open={!!confirming}
        onClose={() => setConfirming(null)}
        onConfirm={onDelete}
        title="Dolgozó törlése"
        message={`Biztosan törlöd: ${confirming?.last_name} ${confirming?.first_name}? Az összes hozzá tartozó adat (jelenlét, számfejtés) is törlődik.`}
        confirmLabel="Törlés"
        destructive
        loading={saving}
      />
    </div>
  );
}
