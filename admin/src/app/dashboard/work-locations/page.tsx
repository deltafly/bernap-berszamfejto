'use client';

import { useEffect, useState } from 'react';
import { MapPin, Plus, Pencil, Trash2 } from 'lucide-react';
import { PageHeader, DataTable, type Column } from '@/components/ui/page';
import { Button, Input, Select, Card, Badge, Empty, Spinner } from '@/components/ui/primitives';
import { Modal, Confirm } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface WorkLocation {
  id: string;
  company_id: string;
  name: string;
  address: string | null;
  // Geofence opcionális — ha nincs megadva, a clock-in nem ellenőrződik
  // GPS-szel ezen a helyen (no_location_set).
  center_lat: string | null;
  center_lng: string | null;
  radius_meters: number;
  is_active: boolean;
}
interface Company { id: string; name: string; }

export default function WorkLocationsPage() {
  const toast = useToast();
  const [rows, setRows] = useState<WorkLocation[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<Partial<WorkLocation> | null>(null);
  const [confirming, setConfirming] = useState<WorkLocation | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [r1, r2] = await Promise.all([
        fetch('/api/proxy/v1/work-locations', { cache: 'no-store' }),
        fetch('/api/proxy/v1/companies', { cache: 'no-store' }),
      ]);
      if (r1.ok) setRows(asItems<WorkLocation>(await r1.json()));
      if (r2.ok) setCompanies(asItems<Company>(await r2.json()));
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const onSave = async () => {
    if (!editing || !editing.name) { toast.warning('Név kötelező'); return; }
    setSaving(true);
    try {
      const isNew = !editing.id;
      const url = isNew ? '/api/proxy/v1/work-locations' : `/api/proxy/v1/work-locations/${editing.id}`;
      // Geofence opcionális: üres string -> null (különben backend 422-t adna float-konverzión)
      const payload = {
        ...editing,
        center_lat: editing.center_lat === '' || editing.center_lat == null ? null : editing.center_lat,
        center_lng: editing.center_lng === '' || editing.center_lng == null ? null : editing.center_lng,
      };
      const res = await fetch(url, {
        method: isNew ? 'POST' : 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        toast.success(isNew ? 'Munkahely létrehozva' : 'Munkahely módosítva');
        setEditing(null);
        load();
      } else { toast.error('Mentés sikertelen'); }
    } finally { setSaving(false); }
  };

  const onDelete = async () => {
    if (!confirming) return;
    setSaving(true);
    try {
      const res = await fetch(`/api/proxy/v1/work-locations/${confirming.id}`, { method: 'DELETE' });
      if (res.ok) {
        toast.success('Munkahely törölve');
        setConfirming(null);
        load();
      } else { toast.error('Sikertelen'); }
    } finally { setSaving(false); }
  };

  const cols: Column<WorkLocation>[] = [
    { key: 'name', header: 'Munkahely', cell: (l) => <strong>{l.name}</strong> },
    { key: 'addr', header: 'Cím', cell: (l) => <span className="text-text-secondary">{l.address ?? '—'}</span> },
    { key: 'gps', header: 'GPS-koordináta', cell: (l) => (
        l.center_lat == null || l.center_lng == null
          ? <span className="text-text-tertiary text-xs">— (nincs geofence)</span>
          : <span className="font-mono text-xs">{Number(l.center_lat).toFixed(6)}, {Number(l.center_lng).toFixed(6)}</span>
      ) },
    { key: 'r', header: 'Sugár', align: 'right', cell: (l) => (
        l.center_lat == null ? <span className="text-text-tertiary">—</span> : <span className="font-mono">{l.radius_meters} m</span>
      ) },
    { key: 's', header: '', align: 'right',
      cell: (l) => (
        <div className="flex items-center justify-end gap-1">
          <button onClick={() => setEditing(l)} className="p-1 text-text-tertiary hover:text-accent rounded"><Pencil size={14} /></button>
          <button onClick={() => setConfirming(l)} className="p-1 text-text-tertiary hover:text-danger rounded"><Trash2 size={14} /></button>
        </div>
      )
    },
  ];

  return (
    <div>
      <PageHeader
        breadcrumb="MUNKAHELY & BEOSZTÁS"
        title="Munkahelyek (geofence)"
        description="A cég tényleges munkavégzési pontjai GPS-koordinátával. A clock-in ellenőrzése ezekkel szemben történik."
        actions={<Button variant="primary" icon={<Plus size={16} />} onClick={() => setEditing({ company_id: companies[0]?.id, radius_meters: 100 })}>Új munkahely</Button>}
      />

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : rows.length === 0 ? (
        <Empty title="Nincs még munkahely"
               description="Vegyél fel legalább egy munkahelyet, hogy a geofence ellenőrzés működjön."
               action={<Button variant="primary" onClick={() => setEditing({ company_id: companies[0]?.id, radius_meters: 100 })}>Első munkahely</Button>} />
      ) : (
        <DataTable columns={cols} rows={rows} rowKey={(r) => r.id} />
      )}

      <Modal
        open={!!editing}
        onClose={() => setEditing(null)}
        title={editing?.id ? 'Munkahely szerkesztése' : 'Új munkahely'}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setEditing(null)} disabled={saving}>Mégse</Button>
            <Button variant="primary" onClick={onSave} loading={saving}>Mentés</Button>
          </>
        }
      >
        {editing && (
          <div className="space-y-4">
            <Select
              label="Cég *"
              value={editing.company_id ?? ''}
              onChange={(e) => setEditing({ ...editing, company_id: e.target.value })}
              options={[{ value: '', label: '—' }, ...companies.map(c => ({ value: c.id, label: c.name }))]}
            />
            <Input label="Munkahely neve *" value={editing.name ?? ''}
                   onChange={(e) => setEditing({ ...editing, name: e.target.value })}
                   placeholder="Központi iroda — Eger" />
            <Input label="Cím" value={editing.address ?? ''}
                   onChange={(e) => setEditing({ ...editing, address: e.target.value })}
                   placeholder="3300 Eger, Dobó tér 5." />
            <div className="text-xs text-text-tertiary -mb-1">
              GPS-koordináták <strong>opcionálisak</strong> — ha üresen hagyod,
              ezen a helyen nem fut geofence-ellenőrzés a clock-in-nél.
            </div>
            <div className="grid grid-cols-3 gap-3">
              <Input label="GPS-szélesség (lat)" type="number" step="0.000001"
                     value={editing.center_lat ?? ''}
                     onChange={(e) => setEditing({ ...editing, center_lat: e.target.value })}
                     placeholder="47.902500 (opc.)" />
              <Input label="GPS-hosszúság (lng)" type="number" step="0.000001"
                     value={editing.center_lng ?? ''}
                     onChange={(e) => setEditing({ ...editing, center_lng: e.target.value })}
                     placeholder="20.373300 (opc.)" />
              <Input label="Sugár (m)" type="number"
                     value={editing.radius_meters ?? 100}
                     onChange={(e) => setEditing({ ...editing, radius_meters: Number(e.target.value) })}
                     hint="iroda: 50-100m, építkezés: 200-500m" />
            </div>
            <div className="bg-bg-elevated border border-border rounded p-3 text-xs text-text-secondary">
              <strong className="text-text-primary">Tipp:</strong> a koordinátákat a Google Maps-ből
              másold ki. Jobb klikk a munkahelyre → "Mi van itt?" → a felugró boxban a két szám.
            </div>
          </div>
        )}
      </Modal>

      <Confirm
        open={!!confirming}
        onClose={() => setConfirming(null)}
        onConfirm={onDelete}
        title="Munkahely törlése"
        message={`Biztosan törlöd: ${confirming?.name}? A korábban e helyhez kapcsolt clock-in-ek megmaradnak.`}
        confirmLabel="Törlés"
        destructive
        loading={saving}
      />
    </div>
  );
}
