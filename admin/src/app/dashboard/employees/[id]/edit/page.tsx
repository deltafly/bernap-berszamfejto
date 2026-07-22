'use client';

import { useState, useEffect, use } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ApiError, apiClientFetch } from '@/lib/api';
import { PageHeader } from '@/components/ui/datatable';
import { Button, Card, Spinner, Input, Select, Checkbox } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';

/** A backend EmployeeOut / EmployeeUpdate sémájával egyezik (schemas/__init__.py). */
interface EmployeeForm {
  last_name: string;
  first_name: string;
  personnel_number: string;
  birth_date: string;
  gender: string;
  tax_id: string;
  social_security_id: string;
  email: string;
  phone_e164: string;
  is_active: boolean;
}

const EMPTY: EmployeeForm = {
  last_name: '', first_name: '', personnel_number: '', birth_date: '',
  gender: '', tax_id: '', social_security_id: '', email: '', phone_e164: '',
  is_active: true,
};

export default function EmployeeEditPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const toast = useToast();
  const [form, setForm] = useState<EmployeeForm>(EMPTY);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    apiClientFetch<Partial<EmployeeForm>>(`/v1/employees/${id}`)
      .then((d) => setForm({
        last_name: d.last_name ?? '',
        first_name: d.first_name ?? '',
        personnel_number: d.personnel_number ?? '',
        birth_date: d.birth_date ?? '',
        gender: d.gender ?? '',
        tax_id: d.tax_id ?? '',
        social_security_id: d.social_security_id ?? '',
        email: d.email ?? '',
        phone_e164: d.phone_e164 ?? '',
        is_active: d.is_active ?? true,
      }))
      .catch((err) => toast.error('Betöltés sikertelen', err instanceof ApiError ? err.detail : err.message))
      .finally(() => setLoading(false));
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  function set<K extends keyof EmployeeForm>(key: K, value: EmployeeForm[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function save() {
    if (!form.last_name.trim() || !form.first_name.trim()) {
      toast.error('Hiányzó adat', 'A vezeték- és keresztnév kötelező.');
      return;
    }
    // Csak a kitöltött mezőket küldjük; a pydantic-minták üres stringre 422-t adnának.
    const payload: Record<string, unknown> = {
      last_name: form.last_name.trim(),
      first_name: form.first_name.trim(),
      is_active: form.is_active,
    };
    if (form.personnel_number.trim()) payload.personnel_number = form.personnel_number.trim();
    if (form.birth_date) payload.birth_date = form.birth_date;
    if (form.gender) payload.gender = form.gender;
    const taxDigits = form.tax_id.replace(/\D/g, '');
    if (taxDigits) payload.tax_id = taxDigits;
    if (form.social_security_id.trim()) payload.social_security_id = form.social_security_id.trim();
    if (form.email.trim()) payload.email = form.email.trim();
    if (form.phone_e164.trim()) payload.phone_e164 = form.phone_e164.trim();

    setSaving(true);
    try {
      await apiClientFetch(`/v1/employees/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
      toast.success('Dolgozó módosítva', `${form.last_name} ${form.first_name}`);
      router.push(`/dashboard/employees/${id}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Mentés sikertelen', typeof msg === 'string' ? msg : 'Ellenőrizd a mezőket (adóazonosító 10 számjegy, TAJ 9 számjegy, telefon +36…).');
    } finally {
      setSaving(false);
    }
  }

  if (loading) return <div className="p-8 flex justify-center"><Spinner size="lg" /></div>;

  const fullName = `${form.last_name} ${form.first_name}`.trim() || 'Dolgozó';

  return (
    <div>
      <PageHeader
        title={`${fullName} szerkesztése`}
        subtitle="Törzsadatok módosítása"
        breadcrumbs={[
          { label: 'Dolgozók', href: '/dashboard/employees' },
          { label: fullName, href: `/dashboard/employees/${id}` },
          { label: 'Szerkesztés' },
        ]}
      />

      <Card className="p-6 max-w-3xl">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Input label="Vezetéknév *" value={form.last_name} onChange={(e) => set('last_name', e.target.value)} />
          <Input label="Keresztnév *" value={form.first_name} onChange={(e) => set('first_name', e.target.value)} />
          <Input label="Törzsszám" value={form.personnel_number} onChange={(e) => set('personnel_number', e.target.value)} />
          <Input label="Születési dátum" type="date" value={form.birth_date} onChange={(e) => set('birth_date', e.target.value)} />
          <Select
            label="Nem"
            value={form.gender}
            onChange={(e) => set('gender', e.target.value)}
            options={[
              { value: '', label: '—' },
              { value: 'male', label: 'Férfi' },
              { value: 'female', label: 'Nő' },
            ]}
          />
          <Input label="Adóazonosító jel" value={form.tax_id} onChange={(e) => set('tax_id', e.target.value)} hint="10 számjegy" />
          <Input label="TAJ-szám" value={form.social_security_id} onChange={(e) => set('social_security_id', e.target.value)} hint="pl. 123-456-789" />
          <Input label="E-mail" type="email" value={form.email} onChange={(e) => set('email', e.target.value)} />
          <Input label="Telefonszám" value={form.phone_e164} onChange={(e) => set('phone_e164', e.target.value)} hint="+36…" />
        </div>
        <div className="mt-4">
          <Checkbox label="Aktív dolgozó" checked={form.is_active} onChange={(e) => set('is_active', e.target.checked)} />
        </div>
        <div className="flex items-center gap-2 mt-6">
          <Button variant="primary" onClick={save} loading={saving}>Mentés</Button>
          <Link href={`/dashboard/employees/${id}`}>
            <Button variant="ghost" disabled={saving}>Mégse</Button>
          </Link>
        </div>
      </Card>
    </div>
  );
}
