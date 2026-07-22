'use client';

import { useState } from 'react';
import { Calculator, AlertTriangle } from 'lucide-react';
import { ApiError, apiClientFetch } from '@/lib/api';
import { Button, Card, Input, Select, Stat } from '@/components/ui/primitives';

const MONTHS_HU = ['január', 'február', 'március', 'április', 'május', 'június',
                   'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

const YEARS = [2024, 2025, 2026, 2027];

function formatHuf(n: number): string {
  return new Intl.NumberFormat('hu-HU').format(Math.round(n));
}

/* ─────────────────────────────────────────────────────────────────────────
 * EFO — egyszerűsített foglalkoztatás (2010. évi LXXV. tv.)
 * ───────────────────────────────────────────────────────────────────────── */

const EFO_KINDS: { value: string; label: string }[] = [
  { value: 'mezogazd_idenymunka_1_120', label: 'Mezőgazdasági idénymunka (1–120. nap)' },
  { value: 'mezogazd_idenymunka_121_210', label: 'Mezőgazdasági idénymunka (121–210. nap)' },
  { value: 'turisztikai_idenymunka', label: 'Turisztikai idénymunka' },
  { value: 'alkalmi_munka', label: 'Alkalmi munka' },
  { value: 'filmipari_statiszta', label: 'Filmipari statiszta' },
];

const EFO_SKILLS: { value: string; label: string }[] = [
  { value: 'unskilled', label: 'Szakképzettséget nem igénylő' },
  { value: 'skilled', label: 'Szakképzettséget igénylő' },
];

interface EfoResult {
  daily_kozteher: number;
  total_kozteher: number;
  total_gross_wage: number;
  daily_exempt_cap: number;
  total_exempt_cap: number;
  over_cap_taxable_amount: number;
  pension_accrual_base_estimated: number;
  net_payable: number;
  warnings: string[];
}

function EfoCalculator() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [kind, setKind] = useState(EFO_KINDS[0].value);
  const [skill, setSkill] = useState('unskilled');
  const [daysWorked, setDaysWorked] = useState('1');
  const [dailyWage, setDailyWage] = useState('');
  const [daysYtd, setDaysYtd] = useState('0');
  const [result, setResult] = useState<EfoResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function calc() {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClientFetch<EfoResult>('/v1/calc/efo', {
        method: 'POST',
        body: JSON.stringify({
          period_year: year,
          period_month: month,
          efo_kind: kind,
          skill_level: skill,
          days_worked: Number(daysWorked),
          daily_gross_wage: Number(dailyWage),
          days_used_ytd_before: Number(daysYtd || 0),
        }),
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.detail : (err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card className="p-6">
      <h2 className="font-semibold text-lg mb-1">EFO — egyszerűsített foglalkoztatás</h2>
      <p className="text-sm text-text-secondary mb-5">
        Közteher és adómentes keret egy bevallási időszakra (2010. évi LXXV. tv.). A napi
        közteher és az adómentes napi keret a hatályos minimálbérből, nem hardkódolva.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-4">
        <Select label="Év" value={String(year)} onChange={(e) => setYear(Number(e.target.value))}
          options={YEARS.map((y) => ({ value: String(y), label: String(y) }))} />
        <Select label="Hónap" value={String(month)} onChange={(e) => setMonth(Number(e.target.value))}
          options={MONTHS_HU.map((m, i) => ({ value: String(i + 1), label: m }))} />
        <Select label="Foglalkoztatás típusa" value={kind} onChange={(e) => setKind(e.target.value)}
          options={EFO_KINDS} />
        <Select label="Szakképzettség" value={skill} onChange={(e) => setSkill(e.target.value)}
          options={EFO_SKILLS} />
        <Input label="Ledolgozott napok" type="number" min={1} max={31}
          value={daysWorked} onChange={(e) => setDaysWorked(e.target.value)} />
        <Input label="Napi bruttó bér (Ft)" type="number" min={0} placeholder="pl. 20000"
          value={dailyWage} onChange={(e) => setDailyWage(e.target.value)} />
        <Input label="Évközben már felhasznált napok" type="number" min={0} max={365}
          value={daysYtd} onChange={(e) => setDaysYtd(e.target.value)} />
      </div>
      <Button variant="primary" icon={<Calculator size={14} />} onClick={calc} loading={loading}
        disabled={!dailyWage}>
        Számítás
      </Button>

      {error && (
        <div className="text-sm mt-5 flex items-start gap-2">
          <AlertTriangle size={15} className="text-warning mt-0.5" />
          <span><strong className="text-warning">Nem számítható:</strong> {error}</span>
        </div>
      )}

      {result && (
        <div className="mt-6">
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-4">
            <Stat label="Napi közteher" value={`${formatHuf(result.daily_kozteher)} Ft`} />
            <Stat label="Összes közteher" value={`${formatHuf(result.total_kozteher)} Ft`} tone="warning" />
            <Stat label="Bruttó bér összesen" value={`${formatHuf(result.total_gross_wage)} Ft`} />
            <Stat label="Adómentes napi keret" value={`${formatHuf(result.daily_exempt_cap)} Ft`} />
            <Stat label="Adómentes keret összesen" value={`${formatHuf(result.total_exempt_cap)} Ft`} />
            <Stat label="Keret feletti adóköteles" value={`${formatHuf(result.over_cap_taxable_amount)} Ft`}
              tone={result.over_cap_taxable_amount > 0 ? 'warning' : 'neutral'} />
            <Stat label="Becsült nyugdíjalap" value={`${formatHuf(result.pension_accrual_base_estimated)} Ft`} />
            <Stat label="Nettó kifizetendő" value={`${formatHuf(result.net_payable)} Ft`} tone="success" />
          </div>
          {result.warnings.length > 0 && (
            <ul className="text-sm text-text-secondary list-disc list-inside space-y-1">
              {result.warnings.map((w, i) => <li key={i}>{w}</li>)}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}

/* ─────────────────────────────────────────────────────────────────────────
 * Átalányadó — egyéni vállalkozó éves SZJA (Szja 50–56. §)
 * ───────────────────────────────────────────────────────────────────────── */

const COST_SHARES: { value: string; label: string }[] = [
  { value: '40', label: '40% — általános' },
  { value: '80', label: '80% — Szja 53. § (2) tevékenységek' },
  { value: '90', label: '90% — kiskereskedelem' },
];

interface FlatTaxResult {
  annual_tax_exempt_cap: number;
  deductible_cost_amount: number;
  annual_tax_base: number;
  tax_exempt_amount: number;
  annual_taxable_amount: number;
  annual_szja: number;
  warnings: string[];
}

function FlatTaxCalculator() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [revenue, setRevenue] = useState('');
  const [costShare, setCostShare] = useState('40');
  const [result, setResult] = useState<FlatTaxResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function calc() {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClientFetch<FlatTaxResult>('/v1/calc/flat-tax', {
        method: 'POST',
        body: JSON.stringify({
          period_year: year,
          annual_gross_revenue: Number(revenue),
          cost_share_percent: Number(costShare),
        }),
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err instanceof ApiError ? err.detail : (err as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card className="p-6">
      <h2 className="font-semibold text-lg mb-1">Átalányadó — egyéni vállalkozó éves SZJA</h2>
      <p className="text-sm text-text-secondary mb-5">
        Éves SZJA átalányadózó EV-nek (Szja 50–56. §). Az adómentes plafon az éves
        minimálbér fele (Szja 53. § (5)), a hatályos minimálbérből számolva.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-4">
        <Select label="Adóév" value={String(year)} onChange={(e) => setYear(Number(e.target.value))}
          options={YEARS.map((y) => ({ value: String(y), label: String(y) }))} />
        <Input label="Éves bevétel (Ft)" type="number" min={0} placeholder="pl. 12000000"
          value={revenue} onChange={(e) => setRevenue(e.target.value)} />
        <Select label="Költséghányad" value={costShare} onChange={(e) => setCostShare(e.target.value)}
          options={COST_SHARES} />
      </div>
      <Button variant="primary" icon={<Calculator size={14} />} onClick={calc} loading={loading}
        disabled={!revenue}>
        Számítás
      </Button>

      {error && (
        <div className="text-sm mt-5 flex items-start gap-2">
          <AlertTriangle size={15} className="text-warning mt-0.5" />
          <span><strong className="text-warning">Nem számítható:</strong> {error}</span>
        </div>
      )}

      {result && (
        <div className="mt-6">
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4 mb-4">
            <Stat label="Adómentes plafon (éves)" value={`${formatHuf(result.annual_tax_exempt_cap)} Ft`} />
            <Stat label="Költséghányad összege" value={`${formatHuf(result.deductible_cost_amount)} Ft`} />
            <Stat label="Adóalap (bevétel − költség)" value={`${formatHuf(result.annual_tax_base)} Ft`} />
            <Stat label="Mentesített rész" value={`${formatHuf(result.tax_exempt_amount)} Ft`} tone="success" />
            <Stat label="Adóköteles rész" value={`${formatHuf(result.annual_taxable_amount)} Ft`}
              tone={result.annual_taxable_amount > 0 ? 'warning' : 'neutral'} />
            <Stat label="Éves SZJA (15%)" value={`${formatHuf(result.annual_szja)} Ft`} tone="warning" />
          </div>
          {result.warnings.length > 0 && (
            <ul className="text-sm text-text-secondary list-disc list-inside space-y-1">
              {result.warnings.map((w, i) => <li key={i}>{w}</li>)}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}

export default function CalculatorsPage() {
  return (
    <div className="px-8 py-6">
      <div className="mb-8">
        <div className="eyebrow mb-1">ADÓZÁSI KALKULÁTOROK</div>
        <h1 className="text-3xl font-bold tracking-tight">Kalkulátorok</h1>
        <p className="text-text-secondary mt-2 max-w-2xl">
          Eseti adózási számítások a hatályos minimálbér- és adókonstansokból — nem
          perzisztálnak bérszámfejtést. A végkielégítés-számítás a dolgozó adatlapján érhető el.
        </p>
      </div>

      <div className="flex flex-col gap-6">
        <EfoCalculator />
        <FlatTaxCalculator />
      </div>
    </div>
  );
}
