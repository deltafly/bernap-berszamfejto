'use client';

import { useEffect, useState } from 'react';
import { ClipboardList, Download } from 'lucide-react';
import { PageHeader, FilterBar } from '@/components/ui/page';
import { Button, Select, Card, Empty, Spinner } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';

interface Employee { id: string; last_name: string; first_name: string; personnel_number?: string; }

const MONTHS = ['január', 'február', 'március', 'április', 'május', 'június',
                'július', 'augusztus', 'szeptember', 'október', 'november', 'december'];

export default function TimesheetPage() {
  const toast = useToast();
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [employee, setEmployee] = useState('');
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);
  const [loading, setLoading] = useState(false);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' })
      .then(r => r.ok ? r.json() : [])
      .then(setEmployees);
  }, []);

  const onDownload = async () => {
    if (!employee) { toast.warning('Válassz dolgozót'); return; }
    setDownloading(true);
    try {
      const url = `/api/proxy/v1/timesheets/${employee}/${year}/${month}.pdf`;
      const res = await fetch(url);
      if (res.ok) {
        const blob = await res.blob();
        const u = URL.createObjectURL(blob);
        const a = document.createElement('a');
        const emp = employees.find(e => e.id === employee);
        a.href = u;
        a.download = `jelenleti_${emp?.last_name}_${year}_${String(month).padStart(2, '0')}.pdf`;
        a.click();
        URL.revokeObjectURL(u);
        toast.success('Jelenléti ív letöltve');
      } else {
        toast.error('Sikertelen', `HTTP ${res.status}`);
      }
    } finally { setDownloading(false); }
  };

  return (
    <div>
      <PageHeader
        breadcrumb="MUNKAÜGY"
        title="Jelenléti ív"
        description="Mt. 134. § szerinti havi jelenléti ív PDF formátumban — a clock-in adatokból összeállítva."
      />

      <Card>
        <div className="grid grid-cols-3 gap-4 mb-6">
          <Select
            label="Dolgozó"
            value={employee}
            onChange={(e) => setEmployee(e.target.value)}
            options={[{ value: '', label: '— Válassz —' }, ...employees.map(emp => ({
              value: emp.id, label: `${emp.last_name} ${emp.first_name} ${emp.personnel_number ? `(${emp.personnel_number})` : ''}`,
            }))]}
          />
          <Select
            label="Év"
            value={String(year)}
            onChange={(e) => setYear(Number(e.target.value))}
            options={[2024, 2025, 2026, 2027].map(y => ({ value: String(y), label: String(y) }))}
          />
          <Select
            label="Hónap"
            value={String(month)}
            onChange={(e) => setMonth(Number(e.target.value))}
            options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))}
          />
        </div>

        <Button variant="primary" icon={<Download size={16} />} onClick={onDownload} loading={downloading} disabled={!employee || downloading}>
          Jelenléti ív letöltése PDF-ben
        </Button>

        <div className="mt-6 bg-bg-elevated border border-border rounded p-4">
          <h3 className="font-semibold text-text-primary mb-2 text-sm">Mit tartalmaz?</h3>
          <ul className="text-xs text-text-secondary space-y-1 list-disc list-inside">
            <li>Naponkénti munkaórák (clock-in és clock-out alapján)</li>
            <li>Túlóra-órák kiemelve</li>
            <li>Hétvégi és ünnepnapi munka</li>
            <li>Havi össz óraszám és túlóra-keret felhasználás</li>
            <li>Munkavállalói és munkáltatói aláírás-helyek</li>
            <li>Mt. 134. § hivatkozással</li>
          </ul>
        </div>
      </Card>
    </div>
  );
}
