'use client';

import { useEffect, useMemo, useState } from 'react';
import { FolderTree, Download, FileText, Search } from 'lucide-react';
import { PageHeader, FilterBar } from '@/components/ui/page';
import { Button, Input, Select, Card, Badge, Empty, Spinner, Textarea } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';

interface DocType {
  code: string;
  label_hu: string;
  description: string;
  needs_pay_history: number;
}

interface Employee { id: string; last_name: string; first_name: string; personnel_number?: string; }

const CATEGORY_MAP: Record<string, { label: string; codes: string[] }> = {
  'Belépéskor': {
    label: 'Belépéskor',
    codes: ['munkaszerzodes', 'gdpr-tajekoztato', 'munkavedelmi-oktatas', 'tuzvedelmi-oktatas',
            'kollektiv-szerzodes-elfogadas', 'alkalmassagi-vizsgalat'],
  },
  'Próbaidő': { label: 'Próbaidő', codes: ['probaidos-ertekeles'] },
  'Folyamatosan': {
    label: 'Folyamatosan',
    codes: ['munkaltatoi-igazolas', 'jovedelem-igazolas', 'tb-jogviszony-igazolas'],
  },
  'Adóelőleg': {
    label: 'Adóelőleg-nyilatkozatok',
    codes: ['ny29-csaladi-kedvezmeny', 'ny30-elso-hazasok', 'ny32-fiatalok-kedvezmenye'],
  },
  'Adóév vége': { label: 'Adóév végén', codes: ['m30-jovedelem-igazolas'] },
  'Kérelmek': {
    label: 'Kérelmek',
    codes: ['berelolg-igenyles', 'szabadsag-engedelyezo'],
  },
  'Fegyelmi': { label: 'Fegyelmi', codes: ['igazolatlan-figyelmeztetes'] },
  'Vagyonkezelés': { label: 'Vagyonnyilatkozat', codes: ['vagyonnyilatkozat'] },
  'Megszűnés': {
    label: 'Megszűnéskor',
    codes: ['felmondas-munkaltatoi', 'felmondas-munkavallaloi',
            'kozos-megegyezes', 'felmentes-munkavegzes-alol', 'kilepo-igazolas'],
  },
};

export default function DocumentsPage() {
  const toast = useToast();
  const [types, setTypes] = useState<DocType[]>([]);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const [generating, setGenerating] = useState<{ doc: DocType; emp: string; extras: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    Promise.all([
      fetch('/api/proxy/v1/documents/types', { cache: 'no-store' }).then(r => r.ok ? r.json() : []),
      fetch('/api/proxy/v1/employees?limit=200', { cache: 'no-store' }).then(r => r.ok ? r.json() : []),
    ]).then(([t, e]) => {
      setTypes(t);
      setEmployees(e);
      setLoading(false);
    });
  }, []);

  const filtered = useMemo(() => types.filter(t => {
    if (activeCategory !== 'all' && !CATEGORY_MAP[activeCategory]?.codes.includes(t.code)) return false;
    if (!search) return true;
    const s = search.toLowerCase();
    return t.label_hu.toLowerCase().includes(s) || t.description.toLowerCase().includes(s);
  }), [types, search, activeCategory]);

  const onGenerate = async () => {
    if (!generating) return;
    setBusy(true);
    try {
      let extras = {};
      try { if (generating.extras) extras = JSON.parse(generating.extras); }
      catch { toast.warning('Hibás JSON az extras-ban'); setBusy(false); return; }

      const res = await fetch(`/api/proxy/v1/documents/${generating.doc.code}.pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ employee_id: generating.emp, extras }),
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `${generating.doc.code}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        toast.success('PDF generálva', generating.doc.label_hu);
        setGenerating(null);
      } else {
        const e = await res.json().catch(() => ({}));
        toast.error('Generálás sikertelen', e.detail || `HTTP ${res.status}`);
      }
    } finally { setBusy(false); }
  };

  return (
    <div>
      <PageHeader
        breadcrumb="ADMINISZTRÁCIÓ"
        title="HR-dokumentumok"
        description={`${types.length} elérhető sablon — magyar bér- és munkaügyi jogszabályok szerint generálva.`}
      />

      <FilterBar>
        <div className="flex items-center gap-2 flex-1">
          <Search size={16} className="text-text-tertiary" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Keresés sablonok között..."
            className="bg-transparent outline-none flex-1 text-sm placeholder:text-text-tertiary"
          />
        </div>
        <Select
          value={activeCategory}
          onChange={(e) => setActiveCategory(e.target.value)}
          options={[
            { value: 'all', label: 'Mind a kategóriák' },
            ...Object.entries(CATEGORY_MAP).map(([k, v]) => ({ value: k, label: v.label })),
          ]}
        />
      </FilterBar>

      {loading ? (
        <Card className="flex justify-center"><Spinner /></Card>
      ) : (
        <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((d) => (
            <button
              key={d.code}
              onClick={() => setGenerating({ doc: d, emp: employees[0]?.id ?? '', extras: '{}' })}
              className="bg-bg-card border border-border rounded-lg p-4 text-left hover:border-accent transition group"
            >
              <div className="flex items-start gap-3">
                <div className="text-accent mt-0.5"><FileText size={18} /></div>
                <div className="flex-1 min-w-0">
                  <h3 className="font-semibold text-text-primary group-hover:text-accent transition truncate">{d.label_hu}</h3>
                  <p className="text-xs text-text-secondary mt-1 line-clamp-2">{d.description}</p>
                  {d.needs_pay_history > 0 && (
                    <Badge tone="warning">{d.needs_pay_history} havi bér-előzmény</Badge>
                  )}
                </div>
              </div>
            </button>
          ))}
        </div>
      )}

      <Modal
        open={!!generating}
        onClose={() => setGenerating(null)}
        title={generating?.doc.label_hu ?? ''}
        description={generating?.doc.description}
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setGenerating(null)} disabled={busy}>Mégse</Button>
            <Button variant="primary" icon={<Download size={16} />} onClick={onGenerate} loading={busy}>Generálás PDF-ben</Button>
          </>
        }
      >
        {generating && (
          <div className="space-y-4">
            <Select
              label="Dolgozó *"
              value={generating.emp}
              onChange={(e) => setGenerating({ ...generating, emp: e.target.value })}
              options={[{ value: '', label: '—' }, ...employees.map(emp => ({
                value: emp.id, label: `${emp.last_name} ${emp.first_name} ${emp.personnel_number ? `(${emp.personnel_number})` : ''}`,
              }))]}
            />
            <Textarea
              label="Extra adatok (JSON formátumban, opcionális)"
              value={generating.extras}
              onChange={(e) => setGenerating({ ...generating, extras: e.target.value })}
              placeholder='{"purpose": "Banki hitelkérelem"}'
              rows={6}
            />
            <div className="bg-bg-elevated border border-border rounded p-3 text-xs text-text-secondary">
              <strong className="text-text-primary">Tipp:</strong> Egyes sablonok extra mezőket igényelnek
              (pl. felmondási idő, gyermek-adatok). A pontos JSON-séma a `services/documents/registry.py` fájlban van.
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
