'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  Activity, Building2, Users, Clock, Banknote, FileCheck,
  ChevronRight, AlertCircle, CheckCircle2, CircleDot, ChevronLeft,
  Calendar, AlertTriangle,
} from 'lucide-react';
import { PageHeader } from '@/components/ui/page';
import { Card, Button, Spinner, Empty, Badge } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';

interface CompanyStatus {
  company_id: string;
  company_name: string;
  company_tax_number: string;
  employee_count: number;
  employees_with_bank: number;
  employees_without_bank: number;
  workdays_in_month: number;
  time_entries_present: number;
  time_entries_missing_days: number;
  cafeteria_allocations_count: number;
  pay_run_state: string | null;
  pay_runs_total: number;
  pay_runs_calculated: number;
  pay_runs_finalized: number;
  has_payslips: boolean;
  has_bank_transfer: boolean;
  has_nav_export: boolean;
  overall_status: 'closed' | 'in_progress' | 'incomplete';
}

interface CockpitData {
  tenant_id: string;
  tenant_name: string;
  year: number;
  month: number;
  label_hu: string;
  workdays_in_month: number;
  total_companies: number;
  companies_closed: number;
  companies_in_progress: number;
  companies_incomplete: number;
  companies: CompanyStatus[];
}

const HU_MONTHS = [
  'január', 'február', 'március', 'április', 'május', 'június',
  'július', 'augusztus', 'szeptember', 'október', 'november', 'december',
];

function statusColor(status: string): string {
  if (status === 'closed') return 'success';
  if (status === 'in_progress') return 'accent';
  return 'warning';
}

function statusLabel(status: string): string {
  if (status === 'closed') return 'Lezárva';
  if (status === 'in_progress') return 'Folyamatban';
  return 'Nem kezdődött';
}

function StatusIcon({ ok, partial, label }: { ok: boolean; partial?: boolean; label: string }) {
  if (ok) return (
    <div className="flex items-center gap-1 text-success">
      <CheckCircle2 size={14} />
      <span className="text-xs">{label}</span>
    </div>
  );
  if (partial) return (
    <div className="flex items-center gap-1 text-warning">
      <CircleDot size={14} />
      <span className="text-xs">{label}</span>
    </div>
  );
  return (
    <div className="flex items-center gap-1 text-text-tertiary">
      <AlertCircle size={14} />
      <span className="text-xs">{label}</span>
    </div>
  );
}

export default function CockpitPage() {
  const router = useRouter();
  const toast = useToast();
  const today = new Date();
  const [year, setYear] = useState(today.getFullYear());
  const [month, setMonth] = useState(today.getMonth() + 1);
  const [data, setData] = useState<CockpitData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let aborted = false;
    setLoading(true);
    fetch(`/api/proxy/v1/cockpit/${year}/${month}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const json = await r.json();
        if (!aborted) setData(json);
      })
      .catch((err) => {
        if (!aborted) {
          toast.error('Nem sikerült betölteni a havi adatokat: ' + err.message);
          setData(null);
        }
      })
      .finally(() => { if (!aborted) setLoading(false); });
    return () => { aborted = true; };
  }, [year, month, toast]);

  function prevMonth() {
    if (month === 1) { setYear(year - 1); setMonth(12); }
    else setMonth(month - 1);
  }
  function nextMonth() {
    if (month === 12) { setYear(year + 1); setMonth(1); }
    else setMonth(month + 1);
  }
  function thisMonth() {
    setYear(today.getFullYear());
    setMonth(today.getMonth() + 1);
  }

  return (
    <div className="px-8 py-6">
      <PageHeader
        title="Havi vezérlőpult"
        description="Minden ügyfélcég havi bérszámfejtési státusza egy helyen — jelenléti adatok, cafeteria, számfejtés és exportok."
        actions={
          <div className="flex items-center gap-2">
            <Button variant="ghost" size="sm" onClick={prevMonth} icon={<ChevronLeft size={14} />}>Előző</Button>
            <div className="px-3 py-1.5 bg-bg-elevated border border-border rounded text-sm font-medium min-w-[160px] text-center">
              {data?.label_hu || `${year}. ${HU_MONTHS[month - 1]}`}
            </div>
            <Button variant="ghost" size="sm" onClick={nextMonth}>Következő<ChevronRight size={14} /></Button>
            <Button variant="secondary" size="sm" onClick={thisMonth} icon={<Calendar size={14} />}>Aktuális hónap</Button>
          </div>
        }
      />

      {loading && <div className="flex flex-col items-center justify-center py-16 gap-3"><Spinner size="lg" /><div className="text-sm text-text-secondary">Adatok betöltése...</div></div>}

      {!loading && !data && (
        <Empty
          title="Nem sikerült betölteni"
          description="Próbáld újra később, vagy ellenőrizd a backend kapcsolatot."
        />
      )}

      {!loading && data && data.total_companies === 0 && (
        <Empty
          title="Még nincs egy céged sem"
          description="A cockpit akkor érdekes, ha legalább 1 ügyfélcéged van."
          action={<Button variant="primary" onClick={() => router.push('/dashboard/companies')}>Cégek kezelése</Button>}
        />
      )}

      {!loading && data && data.total_companies > 0 && (
        <>
          {/* Összesítő kártyák */}
          <div className="grid grid-cols-1 sm:grid-cols-4 gap-4 mb-6">
            <Card className="p-4">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded bg-accent/10 text-accent"><Building2 size={20} /></div>
                <div>
                  <div className="text-2xl font-bold text-text-primary">{data.total_companies}</div>
                  <div className="text-xs text-text-secondary">összes cég</div>
                </div>
              </div>
            </Card>
            <Card className="p-4">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded bg-success/10 text-success"><CheckCircle2 size={20} /></div>
                <div>
                  <div className="text-2xl font-bold text-text-primary">{data.companies_closed}</div>
                  <div className="text-xs text-text-secondary">lezárt hónap</div>
                </div>
              </div>
            </Card>
            <Card className="p-4">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded bg-info/10 text-info"><CircleDot size={20} /></div>
                <div>
                  <div className="text-2xl font-bold text-text-primary">{data.companies_in_progress}</div>
                  <div className="text-xs text-text-secondary">folyamatban</div>
                </div>
              </div>
            </Card>
            <Card className="p-4">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded bg-warning/10 text-warning"><AlertTriangle size={20} /></div>
                <div>
                  <div className="text-2xl font-bold text-text-primary">{data.companies_incomplete}</div>
                  <div className="text-xs text-text-secondary">még nem kezdődött</div>
                </div>
              </div>
            </Card>
          </div>

          <div className="mb-3 text-xs text-text-secondary">
            Munkanapok ebben a hónapban: <b>{data.workdays_in_month}</b>
          </div>

          {/* Cégenkénti táblázat */}
          <Card className="overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-bg-elevated border-b border-border">
                <tr className="text-left text-xs uppercase text-text-tertiary">
                  <th className="px-4 py-3 font-medium">Cég</th>
                  <th className="px-4 py-3 font-medium text-center"><Users size={12} className="inline mr-1" />Dolgozó</th>
                  <th className="px-4 py-3 font-medium text-center"><Clock size={12} className="inline mr-1" />Jelenlét</th>
                  <th className="px-4 py-3 font-medium text-center">Cafeteria</th>
                  <th className="px-4 py-3 font-medium text-center"><Banknote size={12} className="inline mr-1" />Bankszla</th>
                  <th className="px-4 py-3 font-medium text-center">Pay run</th>
                  <th className="px-4 py-3 font-medium text-center"><FileCheck size={12} className="inline mr-1" />Bérlap/NAV</th>
                  <th className="px-4 py-3 font-medium text-center">Státusz</th>
                </tr>
              </thead>
              <tbody>
                {data.companies.map((c) => (
                  <tr key={c.company_id} className="border-b border-border last:border-b-0 hover:bg-bg-hover">
                    <td className="px-4 py-3">
                      <div className="font-medium text-text-primary">{c.company_name}</div>
                      <div className="text-xs text-text-tertiary">{c.company_tax_number}</div>
                    </td>
                    <td className="px-4 py-3 text-center text-text-secondary">
                      {c.employee_count} fő
                    </td>
                    <td className="px-4 py-3 text-center">
                      {c.time_entries_missing_days === 0 ? (
                        <StatusIcon ok={true} label="Teljes" />
                      ) : (
                        <div className="flex items-center justify-center gap-1 text-warning">
                          <AlertTriangle size={14} />
                          <span className="text-xs">{c.time_entries_missing_days} hiány</span>
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <span className={c.cafeteria_allocations_count > 0 ? 'text-text-primary' : 'text-text-tertiary'}>
                        {c.cafeteria_allocations_count}/{c.employee_count}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-center">
                      {c.employees_without_bank > 0 ? (
                        <div className="flex items-center justify-center gap-1 text-warning">
                          <AlertCircle size={14} />
                          <span className="text-xs">{c.employees_without_bank} hiány</span>
                        </div>
                      ) : (
                        <StatusIcon ok={true} label="OK" />
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      {c.pay_run_state ? (
                        <Badge tone={c.pay_run_state === 'finalized' ? 'success' : 'accent'}>
                          {c.pay_run_state}
                        </Badge>
                      ) : (
                        <span className="text-xs text-text-tertiary">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-center">
                      <div className="flex justify-center gap-2">
                        <StatusIcon ok={c.has_payslips} label="PDF" />
                        <StatusIcon ok={c.has_nav_export} label="NAV" />
                      </div>
                    </td>
                    <td className="px-4 py-3 text-center">
                      <Badge tone={statusColor(c.overall_status) as 'success' | 'warning' | 'neutral'}>
                        {statusLabel(c.overall_status)}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <p className="mt-4 text-xs text-text-tertiary text-center">
            Tipp: kattints a cég nevére a részletekért
          </p>
        </>
      )}
    </div>
  );
}
