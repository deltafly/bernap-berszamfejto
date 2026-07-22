'use client';

import { useState, useEffect, use, useCallback } from 'react';
import Link from 'next/link';
import { ApiError, apiClientFetch } from '@/lib/api';
import { PageHeader, Tabs, FormSection, FormField } from '@/components/ui/datatable';
import { Button, Badge, Card, Spinner, Stat, Input, Select, Checkbox } from '@/components/ui/primitives';
import { Modal, Confirm } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';

interface EmployeeDetail {
  id: string;
  personnel_number: string | null;
  last_name: string;
  first_name: string;
  birth_date: string | null;
  birth_place: string | null;
  mother_name: string | null;
  tax_id: string | null;
  social_security_id: string | null;
  taj: string | null;
  address: string | null;
  bank_account_number: string | null;
}

/** A backend EmploymentOut schema-jával egyezik (api/v1/employments.py). */
interface Employment {
  id: string;
  tenant_id: string;
  employee_id: string;
  kind: string;
  start_date: string;
  end_date: string | null;
  income_type: string;
  weekly_hours: string | null;
  agreed_wage: string | null;
  apply_minimum_wage: boolean;
  pay_via_transfer: boolean;
  created_at: string;
}

interface VacationBalance {
  entitled_days: number;
  used_days: number;
  remaining_days: number;
  breakdown: string;
}

/** A backend SeveranceOut schema-jával egyezik (api/v1/employees.py). */
interface SeveranceResult {
  termination_date: string;
  years_of_service: number;
  monthly_average_wage: number;
  years_until_retirement: number | null;
  base_months: number;
  bonus_months: number;
  total_months: number;
  total_amount: number;
  explanation: string[];
}

/** employment_kind PG-enum → magyar címke. */
const KIND_OPTIONS: { value: string; label: string }[] = [
  { value: 'foglalkozas_fo', label: 'Főfoglalkozás' },
  { value: 'foglalkozas_resz', label: 'Részmunkaidős foglalkoztatás' },
  { value: 'foglalkozas_mellek', label: 'Mellékfoglalkozás' },
  { value: 'nyugdijas_alkalmazott', label: 'Nyugdíjas alkalmazott' },
  { value: 'megbizas', label: 'Megbízási jogviszony' },
  { value: 'tag', label: 'Tag (társas vállalkozás)' },
  { value: 'egyeni_vallalkozo', label: 'Egyéni vállalkozó' },
  { value: 'eva_vallalkozo', label: 'EVA vállalkozó' },
  { value: 'kieg_tev', label: 'Kiegészítő tevékenység' },
  { value: 'mellek_36ora', label: 'Mellékállás (heti 36 óra felett)' },
  { value: 'ekho_15', label: 'EKHO 15%' },
  { value: 'ekho_111', label: 'EKHO 11,1%' },
  { value: 'alkalmi_munka', label: 'Alkalmi munka' },
  { value: 'egyszerusitett_foglalkoztatas', label: 'Egyszerűsített foglalkoztatás' },
];

const INCOME_TYPE_OPTIONS: { value: string; label: string }[] = [
  { value: 'monthly_salary', label: 'Havi fizetés' },
  { value: 'hourly_wage', label: 'Órabér' },
  { value: 'entrepreneur_withdrawal', label: 'Vállalkozói kivét' },
];

const KIND_LABEL = Object.fromEntries(KIND_OPTIONS.map((o) => [o.value, o.label]));
const INCOME_TYPE_LABEL = Object.fromEntries(INCOME_TYPE_OPTIONS.map((o) => [o.value, o.label]));

const MONTHS_HU = ['január', 'február', 'március', 'április', 'május', 'június',
                   'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

/** personal_credit_kind PG-enum → magyar címke (NAV adóelőleg-nyilatkozatok). */
const PERSONAL_CREDIT_OPTIONS: { value: string; label: string }[] = [
  { value: 'young_under_25', label: '25 év alatti fiatalok kedvezménye' },
  { value: 'young_mother_under_30', label: '30 év alatti anyák kedvezménye' },
  { value: 'mother_of_two', label: 'Kétgyermekes anyák kedvezménye (2026-tól)' },
  { value: 'mother_of_three', label: 'Háromgyermekes anyák kedvezménye' },
  { value: 'mother_of_four', label: 'Négy v. több gyermekes anyák kedvezménye (NÉTAK)' },
  { value: 'newlywed', label: 'Első házasok kedvezménye' },
  { value: 'severely_disabled', label: 'Személyi kedvezmény (súlyos fogyatékosság)' },
];

interface TaxDeclarations {
  family_allowance: {
    tax_year: number;
    month: number;
    eligible_count: number;
    non_eligible_count: number;
    decline_contribution_credit: boolean;
    partner_name: string | null;
    partner_tax_id: string | null;
  } | null;
  personal_credit_kinds: string[];
}

function formatHuf(n: number): string {
  return new Intl.NumberFormat('hu-HU').format(Math.round(n));
}

/** Aktív = nincs vége, vagy a vége a jövőben van. */
function isActiveEmployment(e: Employment): boolean {
  return !e.end_date || e.end_date >= new Date().toISOString().slice(0, 10);
}

const HR_DOCS = [
  { code: 'munkaszerzodes', label: 'Munkaszerződés' },
  { code: 'gdpr-tajekoztato', label: 'GDPR-tájékoztató' },
  { code: 'munkavedelmi-oktatas', label: 'Munkavédelmi oktatás' },
  { code: 'tuzvedelmi-oktatas', label: 'Tűzvédelmi oktatás' },
  { code: 'alkalmassagi-vizsgalat', label: 'Alkalmassági orvosi vizsg.' },
  { code: 'kollektiv-szerzodes-elfogadas', label: 'Kollektív szerz. elfogadás' },
  { code: 'munkaltatoi-igazolas', label: 'Munkáltatói igazolás' },
  { code: 'jovedelem-igazolas', label: 'Jövedelemigazolás' },
  { code: 'tb-jogviszony-igazolas', label: 'TB-jogviszony igazolás' },
  { code: 'ny29-csaladi-kedvezmeny', label: 'NY29 családi kedv.' },
  { code: 'ny30-elso-hazasok', label: 'NY30 első házasok' },
  { code: 'ny32-fiatalok-kedvezmenye', label: 'NY32 25 alattiak kedv.' },
  { code: 'm30-jovedelem-igazolas', label: 'M30 éves jövedelemigazolás' },
  { code: 'berelolg-igenyles', label: 'Bérelőleg-igénylés' },
  { code: 'szabadsag-engedelyezo', label: 'Szabadság-engedélyező' },
  { code: 'igazolatlan-figyelmeztetes', label: 'Igazolatlan távollét fig.' },
  { code: 'probaidos-ertekeles', label: 'Próbaidős értékelés' },
  { code: 'vagyonnyilatkozat', label: 'Vagyonnyilatkozat' },
  { code: 'felmondas-munkaltatoi', label: 'Munkáltatói felmondás' },
  { code: 'felmondas-munkavallaloi', label: 'Munkavállalói felmondás' },
  { code: 'kozos-megegyezes', label: 'Közös megegyezés' },
  { code: 'felmentes-munkavegzes-alol', label: 'Felmentés' },
  { code: 'kilepo-igazolas', label: 'Kilépő igazolás' },
];

interface EmploymentFormState {
  kind: string;
  income_type: string;
  start_date: string;
  end_date: string;
  agreed_wage: string;
  weekly_hours: string;
  apply_minimum_wage: boolean;
  pay_via_transfer: boolean;
}

const EMPTY_FORM: EmploymentFormState = {
  kind: 'foglalkozas_fo',
  income_type: 'monthly_salary',
  start_date: '',
  end_date: '',
  agreed_wage: '',
  weekly_hours: '40',
  apply_minimum_wage: true,
  pay_via_transfer: true,
};

export default function EmployeeDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const [data, setData] = useState<EmployeeDetail | null>(null);
  const [employments, setEmployments] = useState<Employment[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('overview');
  const [vacation, setVacation] = useState<VacationBalance | null>(null);
  const [generatingCode, setGeneratingCode] = useState<string | null>(null);
  const [vacationError, setVacationError] = useState<string | null>(null);

  // Végkielégítés-számítás (Mt. 77. §) állapot
  const [sevDate, setSevDate] = useState(new Date().toISOString().slice(0, 10));
  const [sevExcluded, setSevExcluded] = useState(false);
  const [sevYurOverride, setSevYurOverride] = useState('');
  const [sevResult, setSevResult] = useState<SeveranceResult | null>(null);
  const [sevLoading, setSevLoading] = useState(false);
  const [sevError, setSevError] = useState<string | null>(null);

  const loadSeverance = useCallback(async () => {
    setSevLoading(true);
    setSevError(null);
    try {
      const q = new URLSearchParams({ termination_date: sevDate });
      if (sevExcluded) q.set('excluded_by_77_5', 'true');
      if (sevYurOverride.trim() !== '') q.set('years_until_retirement', sevYurOverride.trim());
      const res = await apiClientFetch<SeveranceResult>(
        `/v1/employees/${id}/severance?${q.toString()}`,
      );
      setSevResult(res);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      setSevResult(null);
      setSevError(msg);
    } finally {
      setSevLoading(false);
    }
  }, [id, sevDate, sevExcluded, sevYurOverride]);

  // Jogviszony-felvétel/szerkesztés modal állapota
  const [formOpen, setFormOpen] = useState(false);
  const [form, setForm] = useState<EmploymentFormState>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Employment | null>(null);
  const [deleting, setDeleting] = useState(false);

  // Adóelőleg-nyilatkozat (családi + személyi kedvezmény) állapot
  const declYear = new Date().getFullYear();
  const [decLoading, setDecLoading] = useState(false);
  const [decSaving, setDecSaving] = useState<'family' | 'personal' | null>(null);
  const [taxYear, setTaxYear] = useState(declYear);
  const [faFromMonth, setFaFromMonth] = useState(1);
  const [faToMonth, setFaToMonth] = useState(12);
  const [eligibleCount, setEligibleCount] = useState('0');
  const [nonEligibleCount, setNonEligibleCount] = useState('0');
  const [declineContrib, setDeclineContrib] = useState(false);
  const [partnerName, setPartnerName] = useState('');
  const [partnerTaxId, setPartnerTaxId] = useState('');
  const [pcKinds, setPcKinds] = useState<Set<string>>(new Set());
  const [pcValidFrom, setPcValidFrom] = useState(`${declYear}-01-01`);
  const [pcValidTo, setPcValidTo] = useState('');

  const loadDeclarations = useCallback(async () => {
    setDecLoading(true);
    try {
      const res = await apiClientFetch<TaxDeclarations>(
        `/v1/employees/${id}/tax-declarations?year=${taxYear}&month=${faFromMonth}`,
      );
      if (res.family_allowance) {
        setEligibleCount(String(res.family_allowance.eligible_count ?? 0));
        setNonEligibleCount(String(res.family_allowance.non_eligible_count ?? 0));
        setDeclineContrib(!!res.family_allowance.decline_contribution_credit);
        setPartnerName(res.family_allowance.partner_name ?? '');
        setPartnerTaxId(res.family_allowance.partner_tax_id ?? '');
      }
      setPcKinds(new Set(res.personal_credit_kinds ?? []));
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Nyilatkozatok betöltése sikertelen', msg);
    } finally {
      setDecLoading(false);
    }
  }, [id, taxYear, faFromMonth, toast]);

  // A nyilatkozat-fül megnyitásakor / év váltáskor betöltjük a tárolt adatot.
  useEffect(() => {
    if (activeTab === 'declarations') loadDeclarations();
    // faFromMonth-ot szándékosan kihagyjuk: ne írja felül a szerkesztést gépelés közben
  }, [activeTab, taxYear]); // eslint-disable-line react-hooks/exhaustive-deps

  async function saveFamilyAllowance() {
    if (faToMonth < faFromMonth) {
      toast.error('Érvénytelen időszak', 'A záró hónap nem lehet korábbi a kezdőnél.');
      return;
    }
    setDecSaving('family');
    try {
      await apiClientFetch(`/v1/employees/${id}/family-allowance`, {
        method: 'PUT',
        body: JSON.stringify({
          tax_year: taxYear,
          from_month: faFromMonth,
          to_month: faToMonth,
          eligible_count: Number(eligibleCount) || 0,
          non_eligible_count: Number(nonEligibleCount) || 0,
          decline_contribution_credit: declineContrib,
          partner_name: partnerName || null,
          partner_tax_id: partnerTaxId || null,
        }),
      });
      toast.success('Családi kedvezmény mentve',
        `${taxYear}. ${MONTHS_HU[faFromMonth - 1]}–${MONTHS_HU[faToMonth - 1]}`);
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Mentés sikertelen', msg);
    } finally {
      setDecSaving(null);
    }
  }

  async function savePersonalCredits() {
    if (pcValidTo && pcValidTo < pcValidFrom) {
      toast.error('Érvénytelen időszak', 'A „meddig" nem lehet korábbi a „mettől"-nél.');
      return;
    }
    setDecSaving('personal');
    try {
      await apiClientFetch(`/v1/employees/${id}/personal-credits`, {
        method: 'PUT',
        body: JSON.stringify({
          kinds: Array.from(pcKinds),
          valid_from: pcValidFrom,
          valid_to: pcValidTo || null,
        }),
      });
      toast.success('Személyi/egyéb kedvezmények mentve',
        pcKinds.size ? `${pcKinds.size} kedvezmény érvényes ${pcValidFrom}-tól` : 'minden kedvezmény törölve');
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Mentés sikertelen', msg);
    } finally {
      setDecSaving(null);
    }
  }

  function togglePcKind(kind: string, on: boolean) {
    setPcKinds((prev) => {
      const next = new Set(prev);
      if (on) next.add(kind); else next.delete(kind);
      return next;
    });
  }

  const loadEmployments = useCallback(() => {
    return apiClientFetch<Employment[]>(`/v1/employees/${id}/employments`)
      .then(setEmployments)
      .catch((err) => toast.error('Jogviszonyok betöltése sikertelen', err.message));
  }, [id, toast]);

  useEffect(() => {
    apiClientFetch<EmployeeDetail>(`/v1/employees/${id}`)
      .then(setData)
      .catch((err) => toast.error(err.message))
      .finally(() => setLoading(false));

    loadEmployments();

    apiClientFetch<VacationBalance>(`/v1/employees/${id}/vacation-balance?year=${new Date().getFullYear()}`)
      .then(setVacation)
      .catch((err) => {
        // 422 = nincs születési dátum (backend explicit jelez). Egyéb hibák silent.
        if (err instanceof ApiError && err.status === 422) {
          setVacationError(err.detail);
        }
      });
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  function openCreateForm() {
    setEditingId(null);
    setForm(EMPTY_FORM);
    setFormOpen(true);
  }

  function openEditForm(e: Employment) {
    setEditingId(e.id);
    setForm({
      kind: e.kind,
      income_type: e.income_type,
      start_date: e.start_date,
      end_date: e.end_date ?? '',
      agreed_wage: e.agreed_wage ?? '',
      weekly_hours: e.weekly_hours ?? '',
      apply_minimum_wage: e.apply_minimum_wage,
      pay_via_transfer: e.pay_via_transfer,
    });
    setFormOpen(true);
  }

  async function submitEmployment() {
    if (!form.start_date) {
      toast.error('Hiányzó adat', 'A kezdő dátum kötelező.');
      return;
    }
    if (form.end_date && form.end_date < form.start_date) {
      toast.error('Érvénytelen időtartam', 'A vége nem lehet korábbi a kezdeténél.');
      return;
    }
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        kind: form.kind,
        income_type: form.income_type,
        start_date: form.start_date,
        apply_minimum_wage: form.apply_minimum_wage,
        pay_via_transfer: form.pay_via_transfer,
      };
      if (form.end_date) payload.end_date = form.end_date;
      if (form.agreed_wage) payload.agreed_wage = form.agreed_wage;
      if (form.weekly_hours) payload.weekly_hours = form.weekly_hours;

      const url = editingId ? `/v1/employments/${editingId}` : `/v1/employees/${id}/employments`;
      await apiClientFetch<Employment>(url, {
        method: editingId ? 'PATCH' : 'POST',
        body: JSON.stringify(payload),
      });
      toast.success(editingId ? 'Jogviszony módosítva' : 'Jogviszony felvéve');
      setFormOpen(false);
      await loadEmployments();
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Mentés sikertelen', msg);
    } finally {
      setSaving(false);
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await apiClientFetch(`/v1/employments/${deleteTarget.id}`, { method: 'DELETE' });
      toast.success('Jogviszony törölve');
      setDeleteTarget(null);
      await loadEmployments();
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : (err as Error).message;
      toast.error('Törlés sikertelen', msg);
    } finally {
      setDeleting(false);
    }
  }

  async function generateDoc(docCode: string, docLabel: string) {
    setGeneratingCode(docCode);
    try {
      const res = await fetch(`/api/proxy/v1/documents/${docCode}.pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ employee_id: id, extras: {} }),
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${docCode}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        toast.success('PDF generálva', docLabel);
      } else {
        const e = await res.json().catch(() => ({}));
        toast.error('Generálás sikertelen', e.detail || `HTTP ${res.status}`);
      }
    } catch (err: any) {
      toast.error('Hálózati hiba', err?.message ?? '');
    } finally {
      setGeneratingCode(null);
    }
  }

  if (loading) return <div className="p-8 flex justify-center"><Spinner size="lg" /></div>;
  if (!data) return <div className="p-8">Nem található.</div>;

  const fullName = `${data.last_name} ${data.first_name}`;
  const activeEmployment = employments.find(isActiveEmployment);

  return (
    <div>
      <PageHeader
        title={fullName}
        subtitle={`Törzsszám: ${data.personnel_number || '—'} · ${activeEmployment ? KIND_LABEL[activeEmployment.kind] ?? activeEmployment.kind : 'nincs aktív jogviszony'}`}
        breadcrumbs={[
          { label: 'Dolgozók', href: '/dashboard/employees' },
          { label: fullName },
        ]}
        actions={
          <Link href={`/dashboard/employees/${id}/edit`}>
            <Button variant="secondary">Szerkesztés</Button>
          </Link>
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        <Stat label="Megállapodott bér" value={`${formatHuf(Number(activeEmployment?.agreed_wage || 0))} Ft`} />
        <Stat label="Kifizetés" value={activeEmployment?.pay_via_transfer === false ? 'Készpénz' : 'Banki átutalás'} />
        {vacation && (
          <>
            <Stat label="Szabadság-keret" value={`${vacation.entitled_days} nap`} />
            <Stat
              label="Maradék"
              value={`${vacation.remaining_days} nap`}
              tone={vacation.remaining_days > 5 ? 'success' : 'warning'}
            />
          </>
        )}
      </div>

      <Tabs
        tabs={[
          { key: 'overview', label: 'Adatok' },
          { key: 'employment', label: 'Jogviszony', count: employments.length },
          { key: 'declarations', label: 'Nyilatkozat' },
          { key: 'documents', label: 'Dokumentumok', count: HR_DOCS.length },
          { key: 'vacation', label: 'Szabadság' },
          { key: 'severance', label: 'Végkielégítés' },
          { key: 'cafeteria', label: 'Cafeteria' },
        ]}
        active={activeTab}
        onChange={setActiveTab}
      />

      {activeTab === 'overview' && (
        <Card className="p-6">
          <FormSection title="Személyes adatok">
            <FormField label="Vezetéknév">{data.last_name}</FormField>
            <FormField label="Keresztnév">{data.first_name}</FormField>
            <FormField label="Anyja neve">{data.mother_name || '—'}</FormField>
            <FormField label="Születési hely, dátum">
              {data.birth_place || '—'} {data.birth_date && `· ${data.birth_date}`}
            </FormField>
            <FormField label="Adóazonosító">
              <span className="font-mono">{data.tax_id || '—'}</span>
            </FormField>
            <FormField label="TAJ">
              <span className="font-mono">{data.social_security_id || data.taj || '—'}</span>
            </FormField>
            <FormField label="Cím" fullWidth>{data.address || '—'}</FormField>
            <FormField label="Bankszámla" fullWidth>
              <span className="font-mono text-xs">{data.bank_account_number || '—'}</span>
            </FormField>
          </FormSection>
        </Card>
      )}

      {activeTab === 'employment' && (
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h3 className="font-semibold">Jogviszonyok</h3>
            <Button variant="primary" size="sm" onClick={openCreateForm}>+ Új jogviszony</Button>
          </div>

          {employments.length === 0 && (
            <p className="text-sm text-text-secondary py-4">
              Még nincs rögzített jogviszony. Vegyél fel egyet az „Új jogviszony” gombbal — ez kell a számfejtéshez.
            </p>
          )}

          {employments.map((e) => (
            <div key={e.id} className="border-b border-border last:border-b-0 py-3">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <span className="font-medium">{KIND_LABEL[e.kind] ?? e.kind}</span>
                  <span className="text-text-tertiary ml-2 text-sm">{INCOME_TYPE_LABEL[e.income_type] ?? e.income_type}</span>
                </div>
                <div className="flex items-center gap-2">
                  <Badge tone={isActiveEmployment(e) ? 'success' : 'neutral'}>
                    {isActiveEmployment(e) ? 'Aktív' : 'Lejárt'}
                  </Badge>
                  <Button variant="ghost" size="sm" onClick={() => openEditForm(e)}>Szerkesztés</Button>
                  <Button variant="ghost" size="sm" onClick={() => setDeleteTarget(e)}>Törlés</Button>
                </div>
              </div>
              <div className="text-sm text-text-secondary">
                {e.start_date} – {e.end_date || 'folyamatos'} ·
                Bér: <span className="font-mono">{e.agreed_wage ? `${formatHuf(Number(e.agreed_wage))} Ft` : '—'}</span> ·
                Heti óra: <span className="font-mono">{e.weekly_hours ?? '—'}</span> ·
                {e.pay_via_transfer ? ' Banki' : ' Készpénz'} ·
                {e.apply_minimum_wage ? ' min.bér véd.' : ' gar. bérmin.'}
              </div>
            </div>
          ))}
        </Card>
      )}

      {activeTab === 'declarations' && (
        <div className="space-y-4">
          <p className="text-sm text-text-secondary">
            Adóelőleg-nyilatkozatok rögzítése. A <strong>cégszintű számfejtés ezekből építi a
            kedvezményeket</strong> — amit itt megadsz, az a következő számfejtéskor érvényesül a nettóban.
          </p>

          {decLoading ? (
            <Card className="flex justify-center p-6"><Spinner /></Card>
          ) : (
            <>
              <Card className="p-6">
                <h3 className="font-semibold mb-1">Családi kedvezmény</h3>
                <p className="text-xs text-text-secondary mb-4">
                  „Kedvezményezett eltartott" = a kedvezményre jogosító gyermek; „eltartott" = a
                  létszámba beszámító, de nem jogosító személy. A nyilatkozat a választott hónaptól
                  az év végéig minden hónapra rögzül (havi bontás).
                </p>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  <Select
                    label="Adóév"
                    value={String(taxYear)}
                    onChange={(e) => setTaxYear(Number(e.target.value))}
                    options={[declYear - 1, declYear, declYear + 1].map((y) => ({ value: String(y), label: String(y) }))}
                  />
                  <Select
                    label="Mettől (hónap)"
                    value={String(faFromMonth)}
                    onChange={(e) => setFaFromMonth(Number(e.target.value))}
                    options={MONTHS_HU.map((m, i) => ({ value: String(i + 1), label: m }))}
                  />
                  <Select
                    label="Meddig (hónap)"
                    value={String(faToMonth)}
                    onChange={(e) => setFaToMonth(Number(e.target.value))}
                    options={MONTHS_HU.map((m, i) => ({ value: String(i + 1), label: m }))}
                  />
                  <Input
                    label="Kedvezményezett eltartottak száma"
                    type="number" min={0} max={20}
                    value={eligibleCount}
                    onChange={(e) => setEligibleCount(e.target.value)}
                  />
                  <Input
                    label="Eltartottak (nem jogosító)"
                    type="number" min={0} max={20}
                    value={nonEligibleCount}
                    onChange={(e) => setNonEligibleCount(e.target.value)}
                  />
                  <Input
                    label="Megosztó partner neve (opcionális)"
                    value={partnerName}
                    onChange={(e) => setPartnerName(e.target.value)}
                  />
                  <Input
                    label="Partner adóazonosítója (opcionális)"
                    value={partnerTaxId}
                    onChange={(e) => setPartnerTaxId(e.target.value)}
                  />
                </div>
                <div className="mt-4">
                  <Checkbox
                    label="Lemond a családi járulékkedvezményről (ritka — alapból érvényesül)"
                    checked={declineContrib}
                    onChange={(e) => setDeclineContrib(e.target.checked)}
                  />
                </div>
                <div className="mt-4">
                  <Button variant="primary" onClick={saveFamilyAllowance} loading={decSaving === 'family'} disabled={decSaving !== null}>
                    Családi kedvezmény mentése
                  </Button>
                </div>
              </Card>

              <Card className="p-6">
                <h3 className="font-semibold mb-1">Személyi és egyéb kedvezmények</h3>
                <p className="text-xs text-text-secondary mb-4">
                  A megadott naptól PONTOSAN a bepipált kedvezmények lesznek érvényesek (a korábbi
                  nyilatkozat lezárul). Üres pipa-halmaz = minden kedvezmény visszavonva ettől a naptól.
                </p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2 mb-4">
                  {PERSONAL_CREDIT_OPTIONS.map((o) => (
                    <Checkbox
                      key={o.value}
                      label={o.label}
                      checked={pcKinds.has(o.value)}
                      onChange={(e) => togglePcKind(o.value, e.target.checked)}
                    />
                  ))}
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <Input
                    label="Érvényes ettől *"
                    type="date"
                    value={pcValidFrom}
                    onChange={(e) => setPcValidFrom(e.target.value)}
                  />
                  <Input
                    label="Érvényes eddig (opcionális)"
                    type="date"
                    value={pcValidTo}
                    onChange={(e) => setPcValidTo(e.target.value)}
                  />
                </div>
                <div className="mt-4">
                  <Button variant="primary" onClick={savePersonalCredits} loading={decSaving === 'personal'} disabled={decSaving !== null}>
                    Személyi kedvezmények mentése
                  </Button>
                </div>
              </Card>
            </>
          )}
        </div>
      )}

      {activeTab === 'documents' && (
        <div>
          <p className="text-sm text-text-secondary mb-4">
            23 HR-dokumentum sablon érhető el. A generálás egyetlen kattintás — a dolgozó adataival kitöltve.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {HR_DOCS.map((d) => (
              <Card key={d.code} className="p-3 hover:bg-bg-hover transition-colors">
                <div className="flex items-center justify-between">
                  <span className="text-sm font-medium">{d.label}</span>
                  <Button size="sm" variant="ghost" onClick={() => generateDoc(d.code, d.label)} loading={generatingCode === d.code} disabled={!!generatingCode}>
                    PDF
                  </Button>
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {activeTab === 'vacation' && vacation && (
        <Card className="p-6">
          <h3 className="font-semibold mb-4">Szabadság-egyenleg ({new Date().getFullYear()})</h3>
          <div className="grid grid-cols-3 gap-4 mb-6">
            <Stat label="Éves jogosultság" value={`${vacation.entitled_days} nap`} />
            <Stat label="Eddig kivett" value={`${vacation.used_days} nap`} />
            <Stat label="Maradék" value={`${vacation.remaining_days} nap`} tone="success" />
          </div>
          <div className="text-sm text-text-secondary">
            <strong>Részletezés (Mt. 116-120. § alapján):</strong> {vacation.breakdown}
          </div>
        </Card>
      )}
      {activeTab === 'vacation' && !vacation && vacationError && (
        <Card className="p-6">
          <h3 className="font-semibold mb-4">Szabadság-egyenleg ({new Date().getFullYear()})</h3>
          <div className="text-sm">
            <strong className="text-warning">Nem számítható:</strong> {vacationError}
          </div>
        </Card>
      )}

      {activeTab === 'severance' && (
        <Card className="p-6">
          <h3 className="font-semibold mb-1">Végkielégítés-számítás (Mt. 77. §)</h3>
          <p className="text-sm text-text-secondary mb-5">
            A szolgálati időt a (legkésőbb kezdődő) jogviszony kezdetétől a kilépésig, a havi
            átlagkeresetet az utolsó jogviszony megállapodott béréből számoljuk. A nyugdíjkorhatárig
            hátralévő évek (Mt. 77. § (4) emelt összeg) a születési dátumból, vagy add meg kézzel.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
            <Input
              label="Kilépés napja"
              type="date"
              value={sevDate}
              onChange={(e) => setSevDate(e.target.value)}
            />
            <Input
              label="Nyugdíjig hátralévő év (opcionális)"
              type="number"
              min={0}
              max={60}
              placeholder="születési dátumból"
              value={sevYurOverride}
              onChange={(e) => setSevYurOverride(e.target.value)}
            />
            <div className="flex items-end pb-1">
              <Checkbox
                label="Kizáró ok (Mt. 77.§(5): nyugdíjas / magatartási-képességi felmondás)"
                checked={sevExcluded}
                onChange={(e) => setSevExcluded(e.target.checked)}
              />
            </div>
          </div>
          <Button variant="primary" onClick={loadSeverance} loading={sevLoading}>
            Számítás
          </Button>

          {sevError && (
            <div className="text-sm mt-5">
              <strong className="text-warning">Nem számítható:</strong> {sevError}
            </div>
          )}

          {sevResult && (
            <div className="mt-6">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-5">
                <Stat label="Szolgálati idő" value={`${sevResult.years_of_service} év`} />
                <Stat label="Havi átlagkereset" value={`${formatHuf(sevResult.monthly_average_wage)} Ft`} />
                <Stat label="Jogosultság" value={`${sevResult.total_months} havi`} hint={`alap ${sevResult.base_months} + emelt ${sevResult.bonus_months}`} />
                <Stat
                  label="Végkielégítés"
                  value={`${formatHuf(sevResult.total_amount)} Ft`}
                  tone={sevResult.total_amount > 0 ? 'success' : 'neutral'}
                />
              </div>
              {sevResult.explanation.length > 0 && (
                <div className="text-sm text-text-secondary">
                  <strong>Indoklás:</strong>
                  <ul className="list-disc list-inside mt-1 space-y-1">
                    {sevResult.explanation.map((line, i) => (
                      <li key={i}>{line}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {activeTab === 'cafeteria' && (
        <Card className="p-6">
          <h3 className="font-semibold mb-4">Cafeteria-allokációk ({new Date().getFullYear()})</h3>
          <p className="text-sm text-text-secondary mb-4">
            A cafeteria-elemek kezelése a Beállítások → Cafeteria menüpont alatt.
          </p>
          <Link href="/dashboard/cafeteria">
            <Button variant="secondary">Cafeteria-kezelés megnyitása</Button>
          </Link>
        </Card>
      )}

      {/* ─── Jogviszony-felvétel modal ─── */}
      <Modal
        open={formOpen}
        onClose={() => !saving && setFormOpen(false)}
        title={editingId ? 'Jogviszony szerkesztése' : 'Új jogviszony'}
        description="A jogviszony a számfejtés alapja — kötelező a bérszámfejtéshez."
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setFormOpen(false)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={submitEmployment} loading={saving}>Mentés</Button>
          </>
        }
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Select
            label="Jogviszony típusa"
            options={KIND_OPTIONS}
            value={form.kind}
            onChange={(ev) => setForm({ ...form, kind: ev.target.value })}
          />
          <Select
            label="Jövedelem típusa"
            options={INCOME_TYPE_OPTIONS}
            value={form.income_type}
            onChange={(ev) => setForm({ ...form, income_type: ev.target.value })}
          />
          <Input
            label="Kezdő dátum *"
            type="date"
            value={form.start_date}
            onChange={(ev) => setForm({ ...form, start_date: ev.target.value })}
          />
          <Input
            label="Záró dátum (opcionális)"
            type="date"
            value={form.end_date}
            onChange={(ev) => setForm({ ...form, end_date: ev.target.value })}
          />
          <Input
            label="Megállapodott bér (Ft)"
            type="number"
            min={0}
            placeholder="pl. 520000"
            value={form.agreed_wage}
            onChange={(ev) => setForm({ ...form, agreed_wage: ev.target.value })}
          />
          <Input
            label="Heti munkaóra"
            type="number"
            min={0}
            max={168}
            step="0.5"
            value={form.weekly_hours}
            onChange={(ev) => setForm({ ...form, weekly_hours: ev.target.value })}
          />
        </div>
        <div className="flex flex-col gap-3 mt-4">
          <Checkbox
            label="Minimálbér-védelem alkalmazása (kikapcsolva: garantált bérminimum)"
            checked={form.apply_minimum_wage}
            onChange={(ev) => setForm({ ...form, apply_minimum_wage: ev.target.checked })}
          />
          <Checkbox
            label="Kifizetés banki átutalással (kikapcsolva: készpénz)"
            checked={form.pay_via_transfer}
            onChange={(ev) => setForm({ ...form, pay_via_transfer: ev.target.checked })}
          />
        </div>
      </Modal>

      <Confirm
        open={!!deleteTarget}
        onClose={() => !deleting && setDeleteTarget(null)}
        onConfirm={confirmDelete}
        title="Jogviszony törlése"
        message={deleteTarget ? `Biztosan törlöd ezt a jogviszonyt? (${KIND_LABEL[deleteTarget.kind] ?? deleteTarget.kind}, ${deleteTarget.start_date})` : ''}
        confirmLabel="Törlés"
        destructive
        loading={deleting}
      />
    </div>
  );
}
