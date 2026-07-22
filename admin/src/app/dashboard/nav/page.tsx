'use client';

import { useEffect, useState } from 'react';
import { FileDown, AlertCircle } from 'lucide-react';
import { Button, Select, Card, Checkbox, Spinner } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface NavFormDef {
  form_kind: string;
  form_year: number;
  form_code: string;
  version: string;
  valid_from: string;
  valid_to: string | null;
}

interface Company { id: string; name: string; }

const FORM_KIND_LABELS: Record<string, string> = {
  monthly_payroll: 'Havi adó- és járulékbevallás',
  monthly_extra_data: 'Havi bevallás (egyéni vállalkozó)',
  quarterly_self_employed: 'Negyedéves bevallás (egyéni vállalkozó)',
  t1041_employment_change: 'Be-/kilépés bejelentő',
  m30_annual: 'Éves jövedelem-igazolás',
};

const MONTHS = ['január', 'február', 'március', 'április', 'május', 'június',
                'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

function filenameFromResponse(res: Response, fallback: string): string {
  const cd = res.headers.get('Content-Disposition') ?? '';
  const m = cd.match(/filename="?([^"]+)"?/);
  return m ? m[1] : fallback;
}

export default function NavPage() {
  const toast = useToast();
  const now = new Date();

  const [forms, setForms] = useState<NavFormDef[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [error, setError] = useState<string | undefined>();
  const [loading, setLoading] = useState(true);

  const [company, setCompany] = useState('');
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() === 0 ? 12 : now.getMonth());
  const [daysBack, setDaysBack] = useState(30);
  const [m30Partial, setM30Partial] = useState(false);
  const [m30From, setM30From] = useState(`${now.getFullYear()}-01-01`);
  const [m30To, setM30To] = useState(now.toISOString().slice(0, 10));
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const [cr, fr] = await Promise.all([
          fetch('/api/proxy/v1/companies', { cache: 'no-store' }),
          fetch('/api/proxy/v1/nav/forms', { cache: 'no-store' }),
        ]);
        if (cr.ok) {
          const cs = asItems<Company>(await cr.json());
          setCompanies(cs);
          if (cs.length) setCompany(cs[0].id);
        }
        if (fr.ok) {
          setForms(asItems<NavFormDef>(await fr.json()));
        } else {
          setError(`Az űrlap-definíciók nem tölthetők be (HTTP ${fr.status}).`);
        }
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Hiba');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const currentYear = now.getFullYear();
  const active = forms.filter((f) => f.form_year === currentYear);
  const archived = forms.filter((f) => f.form_year !== currentYear);

  // Egységes POST→blob letöltés. A NAV-endpointok POST + JSON body-t várnak és
  // bináris .imp-et adnak vissza (a proxy mostantól továbbítja a fájlnevet).
  const generate = async (key: string, url: string, payload: object, fallback: string) => {
    if (!company) {
      toast.error('Nincs cég kiválasztva', 'Előbb válassz céget.');
      return;
    }
    setBusy(key);
    try {
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ company_id: company, ...payload }),
      });
      if (!res.ok) {
        const e = await res.json().catch(() => ({}));
        toast.error('Generálás sikertelen', e.detail || `HTTP ${res.status}`);
        return;
      }
      const blob = await res.blob();
      const name = filenameFromResponse(res, fallback);
      const objUrl = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = objUrl;
      a.download = name;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(objUrl);
      toast.success('IMP-fájl letöltve', name);
    } catch (e) {
      toast.error('Generálás sikertelen', e instanceof Error ? e.message : 'Hiba');
    } finally {
      setBusy(null);
    }
  };

  const onGenerate = (form: NavFormDef) => {
    switch (form.form_kind) {
      case 'monthly_payroll':
        return generate('2608', '/api/proxy/v1/nav/2608/preview',
          { year, month }, `2608M_${year}_${String(month).padStart(2, '0')}.imp`);
      case 't1041_employment_change':
        return generate('t1041', '/api/proxy/v1/nav/t1041/preview',
          { days_back: daysBack }, `26T1041.imp`);
      case 'm30_annual':
        return generate('m30', '/api/proxy/v1/nav/m30',
          m30Partial
            ? { tax_year: year, is_partial_year: true, period_from: m30From, period_to: m30To }
            : { tax_year: year, is_partial_year: false },
          `M30_${year}_${m30Partial ? 'reszleges' : 'eves'}.imp`);
      default:
        return undefined;
    }
  };

  const SUPPORTED = new Set(['monthly_payroll', 't1041_employment_change', 'm30_annual']);

  return (
    <div className="px-8 py-6">
      <div className="flex items-baseline justify-between mb-8">
        <div>
          <div className="eyebrow mb-1">NAV ÁNYK EXPORT</div>
          <h1 className="text-3xl font-bold tracking-tight">Adatszolgáltatások</h1>
          <p className="text-text-secondary mt-2 max-w-2xl">
            Magyar NAV felé kötelező havi/éves bevallások generálása ÁNYK-importálható
            IMP-fájlként, Win-1250 kódolással. A 2026-os formátumok (2608, 26T1041, 26M30) aktívak.
          </p>
        </div>
      </div>

      {error && (
        <div className="card p-4 mb-6 flex items-center gap-3 border-danger/30 bg-danger/5">
          <AlertCircle size={16} className="text-danger" />
          <span className="font-mono text-sm text-danger">Backend hiba: {error}</span>
        </div>
      )}

      <Card className="mb-6">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          <Select
            label="Cég"
            value={company}
            onChange={(e) => setCompany(e.target.value)}
            options={[{ value: '', label: '—' }, ...companies.map(c => ({ value: c.id, label: c.name }))]}
          />
          <Select
            label="Év"
            value={String(year)}
            onChange={(e) => setYear(Number(e.target.value))}
            options={[2024, 2025, 2026, 2027].map(y => ({ value: String(y), label: String(y) }))}
          />
          <Select
            label="Hónap (2608)"
            value={String(month)}
            onChange={(e) => setMonth(Number(e.target.value))}
            options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))}
          />
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-3">
          <Select
            label="Be-/kilépés visszamenőleg (26T1041)"
            value={String(daysBack)}
            onChange={(e) => setDaysBack(Number(e.target.value))}
            options={[
              { value: '8', label: '8 nap (NAV határidő)' },
              { value: '30', label: '30 nap' },
              { value: '90', label: '90 nap' },
            ]}
          />
          <div className="flex items-end pb-1">
            <Checkbox
              label="M30 kilépéses (részleges év)"
              checked={m30Partial}
              onChange={(e) => setM30Partial(e.target.checked)}
            />
          </div>
          {m30Partial && (
            <div className="grid grid-cols-2 gap-2">
              <Select
                label="M30 időszak vége (hó)"
                value={m30To}
                onChange={(e) => setM30To(e.target.value)}
                options={MONTHS.map((mn, i) => {
                  const last = new Date(year, i + 1, 0).getDate();
                  const val = `${year}-${String(i + 1).padStart(2, '0')}-${String(last).padStart(2, '0')}`;
                  return { value: val, label: `${mn} vége` };
                })}
              />
              <Select
                label="kezdet (hó)"
                value={m30From}
                onChange={(e) => setM30From(e.target.value)}
                options={MONTHS.map((mn, i) => ({
                  value: `${year}-${String(i + 1).padStart(2, '0')}-01`,
                  label: `${mn} 1.`,
                }))}
              />
            </div>
          )}
        </div>
      </Card>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : (
        <>
          <section className="mb-10">
            <div className="eyebrow mb-3">2026-OS AKTÍV FORMÁTUMOK</div>
            <div className="grid grid-cols-2 gap-4">
              {active.map((form) => (
                <FormCard
                  key={`${form.form_year}-${form.form_code}`}
                  form={form}
                  active
                  supported={SUPPORTED.has(form.form_kind)}
                  busy={busy !== null}
                  onGenerate={() => onGenerate(form)}
                />
              ))}
            </div>
          </section>

          {archived.length > 0 && (
            <section>
              <div className="eyebrow mb-3 text-text-tertiary">ARCHÍV (PÓTLÓLAGOS BEVALLÁSOKHOZ)</div>
              <div className="card overflow-hidden">
                <table className="w-full">
                  <thead>
                    <tr className="border-b border-border">
                      <th className="text-left px-5 py-3 eyebrow">Év</th>
                      <th className="text-left px-5 py-3 eyebrow">Kód</th>
                      <th className="text-left px-5 py-3 eyebrow">Típus</th>
                      <th className="text-left px-5 py-3 eyebrow">Érvényes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {archived.map((form) => (
                      <tr key={`${form.form_year}-${form.form_code}`} className="text-text-secondary">
                        <td className="px-5 py-3 font-mono">{form.form_year}</td>
                        <td className="px-5 py-3 font-mono font-bold text-text-primary">{form.form_code}</td>
                        <td className="px-5 py-3 text-sm">
                          {FORM_KIND_LABELS[form.form_kind] ?? form.form_kind}
                        </td>
                        <td className="px-5 py-3 font-mono text-xs">
                          {form.valid_from} → {form.valid_to ?? '∞'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}

function FormCard({ form, active, supported, busy, onGenerate }: {
  form: NavFormDef;
  active: boolean;
  supported: boolean;
  busy: boolean;
  onGenerate: () => void;
}) {
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="font-mono text-xs text-text-tertiary mb-1">{form.form_year}</div>
          <div className="font-mono text-2xl font-bold tracking-tight">{form.form_code}</div>
        </div>
        {active && <span className="pill pill-success">AKTÍV</span>}
      </div>

      <div className="text-sm text-text-secondary mb-4">
        {FORM_KIND_LABELS[form.form_kind] ?? form.form_kind}
      </div>

      {supported ? (
        <Button variant="primary" icon={<FileDown size={14} />} onClick={onGenerate} disabled={busy}>
          Generálás (.imp)
        </Button>
      ) : (
        <span className="font-mono text-xs text-text-tertiary">
          Generálás: hamarosan (nincs még backend-endpoint)
        </span>
      )}
    </div>
  );
}
