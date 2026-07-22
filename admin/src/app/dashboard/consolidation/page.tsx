'use client';

import { useEffect, useState } from 'react';
import { BarChart3, Download } from 'lucide-react';
import { PageHeader, DataTable, FilterBar, type Column } from '@/components/ui/page';
import { Button, Select, Card, Empty, Spinner, Stat } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';

interface CompanyKPI {
  company_id: string;
  company_name: string;
  company_tax_number: string;
  employee_count: number;
  total_gross: string;
  total_net: string;
  total_szja: string;
  total_tbj: string;
  total_szocho: string;
  total_nav_payment: string;
  avg_gross_per_employee: string;
  gross_growth_pct: string | null;
}

interface Report {
  tenant_id: string;
  tenant_name: string;
  period_year: number;
  period_month: number;
  label_hu: string;
  total_companies: number;
  total_employees: number;
  grand_total_gross: string;
  grand_total_net: string;
  grand_total_nav: string;
  companies: CompanyKPI[];
}

const MONTHS = ['január', 'február', 'március', 'április', 'május', 'június',
                'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

export default function ConsolidationPage() {
  const toast = useToast();
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() === 0 ? 12 : now.getMonth());
  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const r = await fetch(`/api/proxy/v1/consolidation?year=${year}&month=${month}`, { cache: 'no-store' });
      if (r.ok) setReport(await r.json());
      else if (r.status !== 404) toast.error('Hiba');
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [year, month]);

  const onDownload = () => {
    window.open(`/api/proxy/v1/consolidation/pdf?year=${year}&month=${month}`, '_blank');
  };

  const cols: Column<CompanyKPI>[] = [
    { key: 'name', header: 'Cégnév', cell: (c) => <strong>{c.company_name}</strong> },
    { key: 'tax', header: 'Adószám', cell: (c) => <span className="font-mono text-xs">{c.company_tax_number}</span> },
    { key: 'fo', header: 'Fő', align: 'right', cell: (c) => c.employee_count },
    { key: 'g', header: 'Bruttó', align: 'right',
      cell: (c) => <span className="font-mono">{Number(c.total_gross).toLocaleString('hu-HU')} Ft</span> },
    { key: 'n', header: 'Nettó', align: 'right',
      cell: (c) => <span className="font-mono">{Number(c.total_net).toLocaleString('hu-HU')} Ft</span> },
    { key: 'nav', header: 'NAV', align: 'right',
      cell: (c) => <span className="font-mono">{Number(c.total_nav_payment).toLocaleString('hu-HU')} Ft</span> },
    { key: 'avg', header: 'Átlag/fő', align: 'right',
      cell: (c) => <span className="font-mono text-xs">{Number(c.avg_gross_per_employee).toLocaleString('hu-HU')} Ft</span> },
    {
      key: 'gr', header: 'Növekedés', align: 'right',
      cell: (c) => {
        if (c.gross_growth_pct === null) return '—';
        const v = Number(c.gross_growth_pct);
        return <span className={`font-mono ${v > 0 ? 'text-success' : v < 0 ? 'text-danger' : ''}`}>
          {v > 0 ? '+' : ''}{v.toFixed(1)}%
        </span>;
      },
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="ÁTTEKINTÉS"
        title="Cégcsoport-összegzés"
        description="A tenant alá tartozó összes cég havi KPI-jainak összesítése. Könyvelőirodáknak hasznos."
        actions={report && <Button variant="primary" icon={<Download size={16} />} onClick={onDownload}>PDF</Button>}
      />

      <FilterBar>
        <Select value={String(year)} onChange={(e) => setYear(Number(e.target.value))}
                options={[2024, 2025, 2026, 2027].map(y => ({ value: String(y), label: String(y) }))} />
        <Select value={String(month)} onChange={(e) => setMonth(Number(e.target.value))}
                options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))} />
      </FilterBar>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : !report || !report.companies?.length ? (
        <Empty title={`${year}. ${MONTHS[month - 1]} — még nincs adat`}
               description="Ennek a hónapnak még nincs számfejtett bére semelyik cégnél." />
      ) : (
        <>
          <div className="grid grid-cols-4 gap-3 mb-4">
            <Stat label="Cégek" value={report.total_companies} />
            <Stat label="Dolgozók" value={report.total_employees} />
            <Stat label="Össz bruttó" value={`${Number(report.grand_total_gross).toLocaleString('hu-HU')} Ft`} />
            <Stat label="Össz NAV" value={`${Number(report.grand_total_nav).toLocaleString('hu-HU')} Ft`} tone="accent" />
          </div>

          <DataTable columns={cols} rows={report.companies} rowKey={(c) => c.company_id} />
        </>
      )}
    </div>
  );
}
