'use client';

import { useState, useEffect, use } from 'react';
import Link from 'next/link';
import { ArrowLeft, Building2, Users, MapPin, Pencil, FileText, AlertCircle } from 'lucide-react';
import { PageHeader } from '@/components/ui/page';
import { Button, Badge, Card, Spinner, Empty } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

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

interface Employee {
  id: string;
  personnel_number: string | null;
  last_name: string;
  first_name: string;
  is_active: boolean;
}

interface WorkLocation {
  id: string;
  name: string;
  address: string | null;
  center_lat: number | null;
  center_lng: number | null;
  radius_meters: number;
}

export default function CompanyDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const toast = useToast();
  const [company, setCompany] = useState<Company | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [workLocations, setWorkLocations] = useState<WorkLocation[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let aborted = false;
    async function load() {
      setLoading(true);
      try {
        const [cRes, eRes, wRes] = await Promise.all([
          fetch(`/api/proxy/v1/companies/${id}`, { cache: 'no-store' }),
          fetch('/api/proxy/v1/employees', { cache: 'no-store' }),
          fetch('/api/proxy/v1/work-locations', { cache: 'no-store' }),
        ]);
        if (aborted) return;
        if (cRes.ok) setCompany(await cRes.json());
        if (eRes.ok) {
          const all = asItems<Employee & { company_id?: string }>(await eRes.json());
          setEmployees(all.filter((x) => (x as any).company_id === id));
        }
        if (wRes.ok) {
          const all = asItems<WorkLocation & { company_id?: string }>(await wRes.json());
          setWorkLocations(all.filter((x) => (x as any).company_id === id));
        }
      } catch (err) {
        if (!aborted) toast.error('Adatbetöltés sikertelen', String(err));
      } finally {
        if (!aborted) setLoading(false);
      }
    }
    load();
    return () => { aborted = true; };
  }, [id, toast]);

  if (loading) return (
    <div className="px-8 py-6">
      <div className="flex items-center justify-center py-16">
        <Spinner size="lg" />
      </div>
    </div>
  );

  if (!company) return (
    <div className="px-8 py-6">
      <Empty
        title="Cég nem található"
        description="A megadott ID-jű cég nem létezik vagy nincs hozzáférésed."
        action={
          <Link href="/dashboard/companies">
            <Button variant="primary" icon={<ArrowLeft size={14} />}>Vissza a céglistára</Button>
          </Link>
        }
      />
    </div>
  );

  const address = [
    company.address_postal_code,
    company.address_city,
    company.address_street_name,
    company.address_house_number,
  ].filter(Boolean).join(' ');

  const activeEmps = employees.filter(e => e.is_active);
  const inactiveEmps = employees.filter(e => !e.is_active);

  return (
    <div className="px-8 py-6">
      <Link href="/dashboard/companies" className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-text-primary mb-3">
        <ArrowLeft size={14} /> Vissza a céglistára
      </Link>

      <PageHeader
        title={company.name}
        description={company.tax_number ?? '—'}
        actions={
          <div className="flex gap-2">
            <Badge tone={company.is_active ? 'success' : 'neutral'}>
              {company.is_active ? 'Aktív' : 'Inaktív'}
            </Badge>
            <Link href={`/dashboard/companies?edit=${company.id}`}>
              <Button variant="secondary" icon={<Pencil size={14} />}>Szerkesztés</Button>
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
        <Card className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded bg-accent/10 text-accent"><Users size={20} /></div>
            <div>
              <div className="text-2xl font-bold text-text-primary">{activeEmps.length}</div>
              <div className="text-xs text-text-secondary">aktív dolgozó</div>
              {inactiveEmps.length > 0 && (
                <div className="text-xs text-text-tertiary">+ {inactiveEmps.length} inaktív</div>
              )}
            </div>
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded bg-accent/10 text-accent"><MapPin size={20} /></div>
            <div>
              <div className="text-2xl font-bold text-text-primary">{workLocations.length}</div>
              <div className="text-xs text-text-secondary">munkahely (geofence)</div>
            </div>
          </div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center gap-3">
            <div className="p-2 rounded bg-accent/10 text-accent"><FileText size={20} /></div>
            <div>
              <div className="text-2xl font-bold text-text-primary">
                {company.bank_account ? '✓' : '✗'}
              </div>
              <div className="text-xs text-text-secondary">
                {company.bank_account ? 'Banki utalás kész' : 'Nincs bankszámla'}
              </div>
            </div>
          </div>
        </Card>
      </div>

      {/* Cég adatai */}
      <Card className="p-6 mb-6">
        <h2 className="text-lg font-semibold text-text-primary mb-4 flex items-center gap-2">
          <Building2 size={18} /> Céginformációk
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
          <div>
            <div className="text-xs text-text-tertiary mb-1">Adószám</div>
            <div className="text-text-primary font-mono">{company.tax_number || '—'}</div>
          </div>
          <div>
            <div className="text-xs text-text-tertiary mb-1">Cégjegyzékszám</div>
            <div className="text-text-primary font-mono">{company.company_registry_number || '—'}</div>
          </div>
          <div className="md:col-span-2">
            <div className="text-xs text-text-tertiary mb-1">Cím</div>
            <div className="text-text-primary">{address || '—'}</div>
          </div>
          <div>
            <div className="text-xs text-text-tertiary mb-1">Email</div>
            <div className="text-text-primary">{company.email || '—'}</div>
          </div>
          <div>
            <div className="text-xs text-text-tertiary mb-1">Telefon</div>
            <div className="text-text-primary">{company.phone || '—'}</div>
          </div>
          <div>
            <div className="text-xs text-text-tertiary mb-1">Bankszámlaszám</div>
            <div className="text-text-primary font-mono">{company.bank_account || '—'}</div>
          </div>
          <div>
            <div className="text-xs text-text-tertiary mb-1">Képviselő</div>
            <div className="text-text-primary">
              {company.representative_name ? `${company.representative_name} (${company.representative_title || 'ügyvezető'})` : '—'}
            </div>
          </div>
        </div>
      </Card>

      {/* Dolgozók */}
      <Card className="p-6 mb-6">
        <h2 className="text-lg font-semibold text-text-primary mb-4 flex items-center gap-2">
          <Users size={18} /> Dolgozók ({activeEmps.length})
        </h2>
        {activeEmps.length === 0 ? (
          <div className="text-sm text-text-tertiary py-4">Még nincs felvett dolgozó ennél a cégnél.</div>
        ) : (
          <table className="w-full text-sm">
            <thead className="bg-bg-elevated text-xs uppercase text-text-tertiary">
              <tr>
                <th className="px-3 py-2 text-left font-medium">Törzsszám</th>
                <th className="px-3 py-2 text-left font-medium">Név</th>
                <th className="px-3 py-2 text-right font-medium">Műveletek</th>
              </tr>
            </thead>
            <tbody>
              {activeEmps.map((e) => (
                <tr key={e.id} className="border-t border-border hover:bg-bg-hover">
                  <td className="px-3 py-2 font-mono text-xs">{e.personnel_number || '—'}</td>
                  <td className="px-3 py-2">{e.last_name} {e.first_name}</td>
                  <td className="px-3 py-2 text-right">
                    <Link href={`/dashboard/employees/${e.id}`} className="text-accent hover:underline text-xs">
                      Részletek →
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {/* Munkahelyek */}
      <Card className="p-6">
        <h2 className="text-lg font-semibold text-text-primary mb-4 flex items-center gap-2">
          <MapPin size={18} /> Munkahelyek ({workLocations.length})
        </h2>
        {workLocations.length === 0 ? (
          <div className="flex items-center gap-2 text-sm text-text-tertiary py-4">
            <AlertCircle size={14} />
            Nincs munkahely megadva — a mobile clock-in nem fog működni geofence-szel.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {workLocations.map((w) => (
              <div key={w.id} className="border border-border rounded p-3">
                <div className="font-medium text-text-primary text-sm">{w.name}</div>
                <div className="text-xs text-text-tertiary">{w.address || '—'}</div>
                <div className="text-xs text-text-secondary mt-1 font-mono">
                  {w.center_lat == null || w.center_lng == null
                    ? <span className="text-text-tertiary">— (nincs geofence)</span>
                    : <>GPS: {w.center_lat.toFixed(4)}, {w.center_lng.toFixed(4)} · sugár: {w.radius_meters}m</>}
                </div>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}
