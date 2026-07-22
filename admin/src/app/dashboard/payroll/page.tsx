'use client';

import { useEffect, useState } from 'react';
import { Wallet, Play, Download, FileText, Eye } from 'lucide-react';
import { PageHeader, DataTable, FilterBar, type Column } from '@/components/ui/page';
import { Button, Select, Card, Badge, Empty, Spinner, Stat } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface PayRun {
  id: string;
  company_id: string;
  employment_id: string;
  employee_id?: string;
  period_year: number;
  period_month: number;
  state: string;
  created_at: string;
  employee_name?: string;
  gross_total?: number;
  net_total?: number;
}

interface Company { id: string; name: string; }

const MONTHS = ['január', 'február', 'március', 'április', 'május', 'június',
                'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

export default function PayrollPage() {
  const toast = useToast();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() === 0 ? 12 : now.getMonth());
  const [company, setCompany] = useState<string>('');
  const [companies, setCompanies] = useState<Company[]>([]);
  const [runs, setRuns] = useState<PayRun[]>([]);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const loadCompanies = async () => {
    const r = await fetch('/api/proxy/v1/companies', { cache: 'no-store' });
    if (r.ok) {
      const cs = asItems<Company>(await r.json());
      setCompanies(cs);
      if (!company && cs.length) setCompany(cs[0].id);
    }
  };

  const loadRuns = async () => {
    if (!company) return;
    setLoading(true);
    try {
      const r = await fetch(`/api/proxy/v1/pay-runs?company_id=${company}&year=${year}&month=${month}`, { cache: 'no-store' });
      if (r.ok) setRuns(asItems<PayRun>(await r.json()));
    } finally { setLoading(false); }
  };

  useEffect(() => { loadCompanies(); }, []);
  useEffect(() => { if (company) loadRuns(); }, [company, year, month]);

  const onRunPayroll = async () => {
    setRunning(true);
    setConfirming(false);
    try {
      const res = await fetch('/api/proxy/v1/pay-runs/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ company_id: company, period_year: year, period_month: month }),
      });
      if (res.ok) {
        const result = await res.json();
        const skipped = result.skipped ?? 0;
        const warnings: string[] = Array.isArray(result.warnings) ? result.warnings : [];
        const parts = [`${result.count ?? '?'} dolgozó számfejtve`];
        if (skipped) parts.push(`${skipped} kihagyva`);
        toast.success('Számfejtés lefutott', parts.join(' · '));
        // A figyelmeztetéseket (pl. hiányzó bér, már létező pay_run) külön jelezzük,
        // hogy ne vesszenek el — eddig a frontend elnyelte őket.
        if (skipped || warnings.length) {
          toast.error('Figyelmeztetések a számfejtésnél',
            warnings.length ? warnings.slice(0, 5).join(' • ') : `${skipped} dolgozó kimaradt (lásd a részleteket).`);
        }
        loadRuns();
      } else {
        const e = await res.json().catch(() => ({}));
        toast.error('Számfejtés sikertelen', e.detail || `HTTP ${res.status}`);
      }
    } finally { setRunning(false); }
  };

  const onDownloadBundle = async () => {
    if (!company) return;
    const url = `/api/proxy/v1/payroll/bundle/${company}/${year}/${month}.zip`;
    window.open(url, '_blank');
  };

  // Cég-szintű havi dokumentumok — mind a payroll_lists.py valódi endpointjaira mutat.
  const docs: { label: string; path: string }[] = company ? [
    { label: 'Bérjegyzék (PDF)', path: `register/${company}/${year}/${month}.pdf` },
    { label: 'Banki átutalás (PDF)', path: `bank-transfer/${company}/${year}/${month}.pdf` },
    { label: 'Banki átutalás (CSV)', path: `bank-transfer/${company}/${year}/${month}.csv` },
    { label: 'Készpénzes jegyzék (PDF)', path: `cash-payout/${company}/${year}/${month}.pdf` },
    { label: 'NAV adó-átutalás (PDF)', path: `nav-payment/${company}/${year}/${month}.pdf` },
    { label: 'Levonási jegyzék (PDF)', path: `deductions/${company}/${year}/${month}.pdf` },
    { label: 'Számfejtett dolgozók (PDF)', path: `settled-employees/${company}/${year}/${month}.pdf` },
    { label: 'Főkönyvi feladás (CSV)', path: `ledger-feed/${company}/${year}/${month}.csv` },
    { label: 'Főkönyvi feladás (XLSX)', path: `ledger-feed/${company}/${year}/${month}.xlsx` },
  ] : [];

  const total = runs.reduce((acc, r) => ({
    gross: acc.gross + (r.gross_total ?? 0),
    net: acc.net + (r.net_total ?? 0),
    count: acc.count + 1,
  }), { gross: 0, net: 0, count: 0 });

  const cols: Column<PayRun>[] = [
    { key: 'name', header: 'Dolgozó', cell: (r) => r.employee_name ?? '—' },
    { key: 'gross', header: 'Bruttó', align: 'right', cell: (r) => <span className="font-mono">{r.gross_total?.toLocaleString('hu-HU') ?? '—'} Ft</span> },
    { key: 'net', header: 'Nettó', align: 'right', cell: (r) => <span className="font-mono font-bold">{r.net_total?.toLocaleString('hu-HU') ?? '—'} Ft</span> },
    {
      key: 'state', header: 'Státusz', cell: (r) => {
        const tone = r.state === 'finalized' ? 'success' : r.state === 'draft' ? 'warning' : 'neutral';
        const label = r.state === 'finalized' ? 'Véglegesítve' : r.state === 'draft' ? 'Vázlat' : r.state;
        return <Badge tone={tone}>{label}</Badge>;
      },
    },
    {
      key: 'actions', header: '', align: 'right', cell: (r) => (
        <div className="flex items-center justify-end gap-3">
          {r.employee_id ? (
            <>
              <a href={`/api/proxy/v1/payroll/payslip/${r.employee_id}/${r.period_year}/${r.period_month}.html`} target="_blank"
                 className="text-text-tertiary hover:text-accent transition flex items-center gap-1 text-xs">
                <Eye size={14} /> Megtekintés
              </a>
              <a href={`/api/proxy/v1/payroll/payslip/${r.employee_id}/${r.period_year}/${r.period_month}.pdf`} target="_blank"
                 className="text-text-tertiary hover:text-accent transition flex items-center gap-1 text-xs">
                <Download size={14} /> Bérlap PDF
              </a>
            </>
          ) : (
            <span className="text-text-tertiary text-xs">—</span>
          )}
        </div>
      ),
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="BÉRSZÁMFEJTÉS"
        title="Havi számfejtés"
        description="A kiválasztott hónapra futtatott számfejtések. A számfejtés lefuttatása után minden dokumentum letölthető."
      />

      <FilterBar>
        <Select
          label=""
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
        <Select
          value={String(month)}
          onChange={(e) => setMonth(Number(e.target.value))}
          options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))}
        />
        <div className="ml-auto flex items-center gap-2">
          <Button variant="secondary" icon={<Download size={16} />} onClick={onDownloadBundle} disabled={runs.length === 0}>
            Letöltés ZIP
          </Button>
          <Button variant="primary" icon={<Play size={16} />} onClick={() => setConfirming(true)} disabled={!company}>
            Számfejtés futtatása
          </Button>
        </div>
      </FilterBar>

      {runs.length > 0 && (
        <div className="grid grid-cols-3 gap-3 mb-4">
          <Stat label="Dolgozók" value={total.count} />
          <Stat label="Össz bruttó" value={`${total.gross.toLocaleString('hu-HU')} Ft`} />
          <Stat label="Össz nettó" value={`${total.net.toLocaleString('hu-HU')} Ft`} tone="accent" />
        </div>
      )}

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : runs.length === 0 ? (
        <Empty
          title={`${year}. ${MONTHS[month - 1]} — még nem futott`}
          description="Indítsd el a számfejtést a 'Számfejtés futtatása' gombbal."
          action={<Button variant="primary" onClick={() => setConfirming(true)} disabled={!company}>Most futtatom</Button>}
        />
      ) : (
        <DataTable columns={cols} rows={runs} rowKey={(r) => r.id} />
      )}

      {runs.length > 0 && (
        <Card className="mt-4">
          <div className="flex items-center gap-2 mb-3">
            <FileText size={16} className="text-text-tertiary" />
            <h3 className="text-sm font-semibold">Havi dokumentumok</h3>
          </div>
          <p className="text-xs text-text-secondary mb-3">
            Cég-szintű listák a kiválasztott hónapra. Ha egy dokumentumhoz nincs adat
            (pl. nincs készpénzes kifizetés), a letöltés 404-et ad.
          </p>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2">
            {docs.map((d) => (
              <a key={d.path} href={`/api/proxy/v1/payroll/${d.path}`} target="_blank"
                 className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-xs text-text-secondary hover:text-accent hover:border-accent transition">
                <Download size={14} /> {d.label}
              </a>
            ))}
          </div>
        </Card>
      )}

      <Modal
        open={confirming}
        onClose={() => setConfirming(false)}
        title="Számfejtés futtatása"
        description={`${year}. ${MONTHS[month - 1]}`}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirming(false)} disabled={running}>Mégse</Button>
            <Button variant="primary" onClick={onRunPayroll} loading={running}>Futtatás</Button>
          </>
        }
      >
        <div className="text-sm text-text-secondary space-y-2">
          <p>
            A számfejtés végigfut a kiválasztott cég összes aktív dolgozóján,
            beleértve a jelenléti adatokat, kedvezményeket, levonásokat és bérpótlékokat.
          </p>
          <ul className="list-disc list-inside text-xs space-y-1">
            <li>Tárgyhónap: <strong>{year}. {MONTHS[month - 1]}</strong></li>
            <li>SZJA, TBJ, SZHO automatikusan számolva</li>
            <li>Mt. 161. § levonási limit alkalmazva</li>
            <li>Bérelőleg-visszafizetések beleszámítva</li>
            <li>Cafeteria-juttatások figyelembe véve</li>
          </ul>
          <p className="text-warning text-xs mt-2">
            Ha már fut egy számfejtés erre a hónapra, az újrafuttatás új revíziót hoz létre.
          </p>
        </div>
      </Modal>
    </div>
  );
}
