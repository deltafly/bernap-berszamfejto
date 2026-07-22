'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Building2, Plus, Pencil, Trash2 } from 'lucide-react';
import { PageHeader, DataTable, type Column } from '@/components/ui/page';
import { Button, Input, Card, Badge, Empty, Spinner } from '@/components/ui/primitives';
import { Modal, Confirm } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';
import {
  validateForm, required, maxLength, emailFormat, hungarianTaxNumber, hungarianBankAccount,
  formatHungarianTaxNumber, formatCompanyRegistryNumber, formatHungarianBankAccount,
  type FormErrors,
} from '@/lib/validation';

interface Company {
  id: string;
  name: string;
  tax_number: string | null;
  company_registry_number: string | null;
  address_postal_code: string | null;
  address_city: string | null;
  address_street_name: string | null;
  address_house_number: string | null;
  email: string | null;
  phone: string | null;
  bank_account: string | null;
  representative_name: string | null;
  representative_title: string | null;
  is_active: boolean;
}

const empty: Partial<Company> = {
  name: '', tax_number: '', company_registry_number: '',
  address_postal_code: '', address_city: '', address_street_name: '', address_house_number: '',
  email: '', phone: '', bank_account: '',
  representative_name: '', representative_title: '',
};

export default function CompaniesPage() {
  const toast = useToast();
  const [rows, setRows] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Partial<Company> | null>(null);
  const [confirming, setConfirming] = useState<Company | null>(null);
  const [saving, setSaving] = useState(false);
  const [errors, setErrors] = useState<FormErrors<Company>>({});

  // Egy mező frissítése + az adott mező hibájának azonnali törlése,
  // hogy a piros üzenet eltűnjön amint a felhasználó javít (#3-as bug).
  const setField = <K extends keyof Company>(key: K, value: Company[K]) => {
    setEditing((prev) => (prev ? { ...prev, [key]: value } : prev));
    setErrors((prev) => {
      if (!(key in prev)) return prev;
      const next = { ...prev };
      delete next[key];
      return next;
    });
  };

  const load = async () => {
    setLoading(true);
    try {
      const res = await fetch('/api/proxy/v1/companies', { cache: 'no-store' });
      if (res.ok) setRows(asItems<Company>(await res.json()));
      else toast.error('Cégek betöltése sikertelen', `HTTP ${res.status}`);
    } catch (e) {
      toast.error('Cégek betöltése sikertelen', String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { load(); }, []);

  // A cég-detail oldal „Szerkesztés" gombja ?edit=<id>-vel ide navigál —
  // a megfelelő céget automatikusan megnyitjuk szerkesztésre (eddig no-op volt).
  useEffect(() => {
    if (loading || rows.length === 0 || editing) return;
    const editId = new URLSearchParams(window.location.search).get('edit');
    if (editId) {
      const c = rows.find((r) => r.id === editId);
      if (c) setEditing(c);
    }
  }, [loading, rows]); // eslint-disable-line react-hooks/exhaustive-deps

  const onSave = async () => {
    if (!editing) return;

    // Validáció
    const errs = validateForm(editing as Record<string, unknown>, {
      name: [required('Cégnév kötelező'), maxLength(200)],
      tax_number: [required('Adószám kötelező'), hungarianTaxNumber()],
      address_postal_code: [maxLength(10)],
      address_city: [maxLength(100)],
      email: [emailFormat()],
      bank_account: [hungarianBankAccount()],
    });
    setErrors(errs);
    if (Object.keys(errs).length > 0) {
      toast.error('Hiba a űrlapon', 'Javítsd a piros mezőket');
      return;
    }

    setSaving(true);
    try {
      const isNew = !editing.id;
      const url = isNew ? '/api/proxy/v1/companies' : `/api/proxy/v1/companies/${editing.id}`;
      const method = isNew ? 'POST' : 'PATCH';
      const res = await fetch(url, {
        method,
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(editing),
      });
      if (res.ok) {
        toast.success(isNew ? 'Cég létrehozva' : 'Cég módosítva');
        setEditing(null);
        load();
      } else {
        const e = await res.json().catch(() => ({}));
        toast.error('Mentés sikertelen', e.detail || `HTTP ${res.status}`);
      }
    } catch (e) {
      toast.error('Hálózati hiba', String(e));
    } finally {
      setSaving(false);
    }
  };

  const onDelete = async () => {
    if (!confirming) return;
    setSaving(true);
    try {
      const res = await fetch(`/api/proxy/v1/companies/${confirming.id}`, { method: 'DELETE' });
      if (res.ok) {
        toast.success('Cég törölve');
        setConfirming(null);
        load();
      } else {
        toast.error('Törlés sikertelen');
      }
    } finally {
      setSaving(false);
    }
  };

  const cols: Column<Company>[] = [
    {
      key: 'name', header: 'Cégnév', cell: (c) => (
        <Link href={`/dashboard/companies/${c.id}`} className="font-medium text-text-primary hover:text-accent">
          {c.name}
        </Link>
      ),
    },
    { key: 'tax', header: 'Adószám', cell: (c) => <span className="font-mono text-xs">{c.tax_number ?? '—'}</span> },
    { key: 'reg', header: 'Cégjegyzékszám', cell: (c) => <span className="font-mono text-xs">{c.company_registry_number ?? '—'}</span> },
    { key: 'city', header: 'Város', cell: (c) => c.address_city ?? '—' },
    { key: 'status', header: 'Státusz', cell: (c) => c.is_active ? <Badge tone="success">aktív</Badge> : <Badge tone="neutral">inaktív</Badge> },
    {
      key: 'actions', header: '', align: 'right', cell: (c) => (
        <div className="flex items-center justify-end gap-1">
          <button onClick={(e) => { e.stopPropagation(); setEditing(c); }}
                  className="p-1 text-text-tertiary hover:text-accent rounded"><Pencil size={14} /></button>
          <button onClick={(e) => { e.stopPropagation(); setConfirming(c); }}
                  className="p-1 text-text-tertiary hover:text-danger rounded"><Trash2 size={14} /></button>
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="MUNKAÜGY"
        title="Cégek"
        description="A tenant által kezelt cégek listája és azok adatai."
        actions={
          <Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditing({ ...empty })}>
            Új cég
          </Button>
        }
      />

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : rows.length === 0 ? (
        <Empty title="Nincs még cég" description="Vegyél fel egy céget, hogy elkezdhesd a számfejtést."
               action={<Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditing({ ...empty })}>Új cég</Button>} />
      ) : (
        <DataTable columns={cols} rows={rows} rowKey={(r) => r.id} />
      )}

      {/* Edit modal */}
      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        title={editing?.id ? 'Cég szerkesztése' : 'Új cég felvétele'}
        size="lg"
        footer={
          <>
            <Button type="button" variant="ghost" onClick={() => setEditing(null)} disabled={saving}>Mégse</Button>
            <Button type="submit" form="company-form" variant="primary" loading={saving}>Mentés</Button>
          </>
        }
      >
        {editing && (
          <form
            id="company-form"
            noValidate
            onSubmit={(e) => { e.preventDefault(); onSave(); }}
            className="grid grid-cols-2 gap-4"
          >
            <Input label="Cégnév *" name="name" autoComplete="organization" required aria-required="true" error={errors.name} value={editing.name ?? ''} onChange={(e) => setField('name', e.target.value)} />
            <Input label="Adószám * (8-1-2)" name="tax_number" inputMode="numeric" required aria-required="true" error={errors.tax_number} value={editing.tax_number ?? ''} onChange={(e) => setField('tax_number', formatHungarianTaxNumber(e.target.value))} placeholder="12345678-2-43" />
            <Input label="Cégjegyzékszám" name="company_registry_number" inputMode="numeric" value={editing.company_registry_number ?? ''} onChange={(e) => setField('company_registry_number', formatCompanyRegistryNumber(e.target.value))} placeholder="01-09-123456" />
            <Input label="Bankszámlaszám" name="bank_account" inputMode="numeric" error={errors.bank_account} value={editing.bank_account ?? ''} onChange={(e) => setField('bank_account', formatHungarianBankAccount(e.target.value))} placeholder="12345678-12345678-12345678" />
            <Input label="Irányítószám" name="address_postal_code" autoComplete="postal-code" error={errors.address_postal_code} value={editing.address_postal_code ?? ''} onChange={(e) => setField('address_postal_code', e.target.value)} />
            <Input label="Város" name="address_city" autoComplete="address-level2" error={errors.address_city} value={editing.address_city ?? ''} onChange={(e) => setField('address_city', e.target.value)} />
            <Input label="Utca" name="address_street_name" autoComplete="address-line1" value={editing.address_street_name ?? ''} onChange={(e) => setField('address_street_name', e.target.value)} />
            <Input label="Házszám" name="address_house_number" value={editing.address_house_number ?? ''} onChange={(e) => setField('address_house_number', e.target.value)} />
            <Input label="Email" type="email" name="email" autoComplete="email" error={errors.email} value={editing.email ?? ''} onChange={(e) => setField('email', e.target.value)} />
            <Input label="Telefon" name="phone" type="tel" autoComplete="tel" value={editing.phone ?? ''} onChange={(e) => setField('phone', e.target.value)} placeholder="+36 1 234 5678" />
            <Input label="Képviselő neve" name="representative_name" value={editing.representative_name ?? ''} onChange={(e) => setField('representative_name', e.target.value)} />
            <Input label="Képviselő pozíciója" name="representative_title" value={editing.representative_title ?? ''} onChange={(e) => setField('representative_title', e.target.value)} placeholder="ügyvezető" />
            {/* rejtett submit, hogy Enter-re is mentsen az űrlap */}
            <button type="submit" className="hidden" aria-hidden="true" tabIndex={-1} />
          </form>
        )}
      </Modal>

      <Confirm
        open={!!confirming}
        onClose={() => setConfirming(null)}
        onConfirm={onDelete}
        title="Cég törlése"
        message={`Biztosan törlöd: ${confirming?.name}? Ez a művelet nem vonható vissza, és minden hozzá tartozó adat (dolgozók, számfejtés, NAV-bejelentések) is törlésre kerül.`}
        confirmLabel="Törlés"
        destructive
        loading={saving}
      />
    </div>
  );
}
