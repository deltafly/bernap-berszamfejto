'use client';

import { useState, useEffect } from 'react';
import Link from 'next/link';
import {
  Upload, Download, AlertCircle, CheckCircle2, FileSpreadsheet, ArrowLeft,
  AlertTriangle,
} from 'lucide-react';
import { PageHeader } from '@/components/ui/page';
import { Button, Card, Spinner, Empty } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';
import { asItems } from '@/lib/api-shape';

interface Company {
  id: string;
  name: string;
}

interface ImportPreview {
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  errors: { row: number; messages: string[] }[];
  sample_rows: Record<string, string>[];
}

interface ImportResult {
  total_rows: number;
  successful: number;
  failed: number;
  errors: { row: number; messages: string[] }[];
  created_employees: { id: string; personnel_number: string; name: string }[];
}

export default function BulkImportPage() {
  const toast = useToast();
  const [companies, setCompanies] = useState<Company[]>([]);
  const [selectedCompany, setSelectedCompany] = useState<string>('');
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [busy, setBusy] = useState(false);

  // Cégek betöltése első renderelésnél
  useEffect(() => {
    fetch('/api/proxy/v1/companies', { cache: 'no-store' })
      .then((r) => r.ok ? r.json() : null)
      .then((json) => {
        if (json) setCompanies(asItems<Company>(json));
      });
  }, []);

  function pickFile(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    if (!f.name.endsWith('.xlsx') && !f.name.endsWith('.csv')) {
      toast.error('Csak Excel (.xlsx) és CSV fájlokat fogadunk el');
      return;
    }
    setFile(f);
    setPreview(null);
    setResult(null);
  }

  async function onPreview() {
    if (!file) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch('/api/proxy/v1/bulk-import/employees/preview', {
        method: 'POST',
        body: fd,
      });
      if (res.ok) {
        setPreview(await res.json());
      } else {
        const err = await res.json().catch(() => ({}));
        toast.error('Előnézet sikertelen', err.detail || `HTTP ${res.status}`);
      }
    } catch (e) {
      toast.error('Hálózati hiba', String(e));
    } finally {
      setBusy(false);
    }
  }

  async function onExecute() {
    if (!file || !selectedCompany) return;
    if (preview && preview.valid_rows === 0) {
      toast.error('Nincs sor importálható', 'Javítsd az Excelt és próbáld újra');
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(`/api/proxy/v1/bulk-import/employees/${selectedCompany}`, {
        method: 'POST',
        body: fd,
      });
      if (res.ok) {
        const r: ImportResult = await res.json();
        setResult(r);
        if (r.successful > 0) {
          toast.success(`${r.successful} dolgozó importálva`,
            r.failed > 0 ? `${r.failed} hibás sor kihagyva` : undefined);
        } else {
          toast.error('Egy dolgozó sem importálódott', 'Ellenőrizd a hibalistát');
        }
      } else {
        const err = await res.json().catch(() => ({}));
        toast.error('Import sikertelen', err.detail || `HTTP ${res.status}`);
      }
    } catch (e) {
      toast.error('Hálózati hiba', String(e));
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setFile(null);
    setPreview(null);
    setResult(null);
  }

  return (
    <div className="px-8 py-6 max-w-4xl">
      <Link href="/dashboard/employees" className="inline-flex items-center gap-1 text-sm text-text-secondary hover:text-text-primary mb-3">
        <ArrowLeft size={14} /> Vissza a dolgozó-listára
      </Link>

      <PageHeader
        title="Tömeges dolgozó-import"
        description="Excel- vagy CSV-fájl feltöltésével több dolgozót vehetsz fel egy lépésben."
      />

      {/* 1. lépés: sablon letöltés */}
      <Card className="p-6 mb-4">
        <h2 className="text-base font-semibold text-text-primary mb-2 flex items-center gap-2">
          <Download size={16} /> 1. Sablon letöltése
        </h2>
        <p className="text-sm text-text-secondary mb-3">
          Töltsd le a CSV-sablont, töltsd ki a dolgozók adataival, majd töltsd fel ide.
        </p>
        <a
          href="/api/proxy/v1/bulk-import/employees/template.csv"
          download="employee_import_template.csv"
        >
          <Button variant="secondary" icon={<Download size={14} />}>
            CSV-sablon letöltése
          </Button>
        </a>
        <div className="mt-3 text-xs text-text-tertiary">
          Kötelező oszlopok: personnel_number, last_name, first_name, tax_id, social_security_id, monthly_wage
        </div>
      </Card>

      {/* 2. lépés: cégválasztás */}
      <Card className="p-6 mb-4">
        <h2 className="text-base font-semibold text-text-primary mb-2 flex items-center gap-2">
          <FileSpreadsheet size={16} /> 2. Cég kiválasztása
        </h2>
        <p className="text-sm text-text-secondary mb-3">
          Melyik céghez tartozzanak az importált dolgozók?
        </p>
        <select
          className="w-full bg-bg-deep border border-border rounded px-3 py-2 text-sm text-text-primary outline-none focus:border-accent"
          value={selectedCompany}
          onChange={(e) => setSelectedCompany(e.target.value)}
        >
          <option value="">— válassz céget —</option>
          {companies.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
      </Card>

      {/* 3. lépés: fájl feltöltés */}
      <Card className="p-6 mb-4">
        <h2 className="text-base font-semibold text-text-primary mb-2 flex items-center gap-2">
          <Upload size={16} /> 3. Fájl feltöltés
        </h2>
        <input
          type="file"
          accept=".xlsx,.csv"
          onChange={pickFile}
          className="block w-full text-sm text-text-secondary file:mr-4 file:py-2 file:px-4 file:rounded file:border-0 file:bg-accent file:text-white file:cursor-pointer hover:file:bg-accent-hover"
        />
        {file && (
          <div className="mt-3 text-xs text-text-tertiary">
            Kiválasztott fájl: <span className="text-text-primary">{file.name}</span> ({(file.size / 1024).toFixed(1)} KB)
          </div>
        )}
        <div className="mt-4 flex gap-2">
          <Button
            variant="secondary"
            onClick={onPreview}
            disabled={!file || busy}
            loading={busy && !result}
          >
            Előnézet (validálás)
          </Button>
          <Button
            variant="primary"
            onClick={onExecute}
            disabled={!file || !selectedCompany || busy || (!!preview && preview.valid_rows === 0)}
            loading={busy && !!result}
          >
            Importálás
          </Button>
          {(preview || result) && (
            <Button variant="ghost" onClick={reset} disabled={busy}>Mégse</Button>
          )}
        </div>
      </Card>

      {/* Előnézet eredmény */}
      {preview && !result && (
        <Card className="p-6 mb-4">
          <h2 className="text-base font-semibold text-text-primary mb-3">Előnézet eredménye</h2>
          <div className="grid grid-cols-3 gap-4 mb-4">
            <div className="text-center p-3 bg-bg-elevated rounded">
              <div className="text-2xl font-bold text-text-primary">{preview.total_rows}</div>
              <div className="text-xs text-text-secondary">összes sor</div>
            </div>
            <div className="text-center p-3 bg-success/10 rounded">
              <div className="text-2xl font-bold text-success">{preview.valid_rows}</div>
              <div className="text-xs text-text-secondary">érvényes</div>
            </div>
            <div className="text-center p-3 bg-warning/10 rounded">
              <div className="text-2xl font-bold text-warning">{preview.invalid_rows}</div>
              <div className="text-xs text-text-secondary">hibás</div>
            </div>
          </div>

          {preview.errors.length > 0 && (
            <div className="mb-4">
              <div className="text-sm font-medium text-text-primary mb-2 flex items-center gap-1">
                <AlertTriangle size={14} className="text-warning" /> Hibák ({preview.errors.length})
              </div>
              <div className="space-y-1 max-h-64 overflow-y-auto">
                {preview.errors.map((e) => (
                  <div key={e.row} className="text-xs bg-bg-elevated border-l-2 border-warning px-3 py-1.5 rounded">
                    <span className="font-medium">{e.row}. sor:</span>{' '}
                    <span className="text-text-secondary">{e.messages.join(', ')}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {preview.sample_rows.length > 0 && (
            <div>
              <div className="text-sm font-medium text-text-primary mb-2">Mintaadatok (első 5 sor)</div>
              <div className="overflow-x-auto">
                <table className="text-xs w-full">
                  <thead className="bg-bg-elevated">
                    <tr>
                      {Object.keys(preview.sample_rows[0]).slice(0, 5).map((k) => (
                        <th key={k} className="px-2 py-1 text-left text-text-tertiary">{k}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {preview.sample_rows.map((r, i) => (
                      <tr key={i} className="border-t border-border">
                        {Object.keys(preview.sample_rows[0]).slice(0, 5).map((k) => (
                          <td key={k} className="px-2 py-1 text-text-secondary">{r[k] || '—'}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Importálás eredménye */}
      {result && (
        <Card className="p-6">
          <h2 className="text-base font-semibold text-text-primary mb-3 flex items-center gap-2">
            <CheckCircle2 size={16} className="text-success" /> Import befejezve
          </h2>
          <div className="grid grid-cols-3 gap-4 mb-4">
            <div className="text-center p-3 bg-bg-elevated rounded">
              <div className="text-2xl font-bold text-text-primary">{result.total_rows}</div>
              <div className="text-xs text-text-secondary">összes sor</div>
            </div>
            <div className="text-center p-3 bg-success/10 rounded">
              <div className="text-2xl font-bold text-success">{result.successful}</div>
              <div className="text-xs text-text-secondary">sikeres</div>
            </div>
            <div className="text-center p-3 bg-warning/10 rounded">
              <div className="text-2xl font-bold text-warning">{result.failed}</div>
              <div className="text-xs text-text-secondary">sikertelen</div>
            </div>
          </div>
          {result.created_employees.length > 0 && (
            <div className="mb-4">
              <div className="text-sm font-medium text-text-primary mb-2">Létrehozott dolgozók</div>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {result.created_employees.map((e) => (
                  <div key={e.id} className="text-xs bg-bg-elevated px-3 py-1.5 rounded flex justify-between">
                    <span className="font-mono">{e.personnel_number}</span>
                    <span className="text-text-secondary">{e.name}</span>
                    <Link href={`/dashboard/employees/${e.id}`} className="text-accent hover:underline">
                      megnyit →
                    </Link>
                  </div>
                ))}
              </div>
            </div>
          )}
          {result.errors.length > 0 && (
            <div>
              <div className="text-sm font-medium text-text-primary mb-2 flex items-center gap-1">
                <AlertCircle size={14} className="text-warning" /> Hibák ({result.errors.length})
              </div>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {result.errors.map((e) => (
                  <div key={e.row} className="text-xs bg-bg-elevated border-l-2 border-warning px-3 py-1.5 rounded">
                    <span className="font-medium">{e.row}. sor:</span>{' '}
                    <span className="text-text-secondary">{e.messages.join(', ')}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
