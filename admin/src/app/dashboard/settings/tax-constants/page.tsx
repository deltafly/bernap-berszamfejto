'use client';

/**
 * Tax-constants kezelő oldal — rendszer-default + tenant-szintű felülírások.
 *
 * Felelősség-megosztási elv:
 *   - A rendszer hivatalos magyar bérszámfejtő-defaultokat ad
 *   - A felhasználó tudatosan felülírhatja ezeket (kötelező indok, auditálva)
 *   - Bármikor visszaállítható a rendszer-default-ra
 *
 * Auditálva: ki, mikor, mit írt felül, miért.
 */
import { useEffect, useState } from 'react';
import { AlertTriangle, RotateCcw, Edit2, Shield } from 'lucide-react';
import { PageHeader } from '@/components/ui/page';
import { Button, Input, Textarea, Card } from '@/components/ui/primitives';
import { Modal } from '@/components/ui/modal';
import { useToast } from '@/components/ui/toast';

interface TaxConstant {
  kind: string;
  valid_from: string;
  valid_to: string | null;
  system_default_value: string;
  effective_value: string;
  is_overridden: boolean;
  override_id?: string;
  override_reason?: string;
  override_created_by_email?: string;
  override_created_at?: string;
}

const KIND_LABELS: Record<string, string> = {
  minimum_wage_gross: 'Minimálbér (bruttó)',
  guaranteed_minimum_wage_gross: 'Garantált bérminimum',
  tax_advance_rate_percent: 'SZJA-rate (%)',
  pension_contribution_rate_percent: 'Nyugdíjjárulék (%)',
  health_insurance_in_kind_rate_percent: 'Eb. természetbeni járulék (%)',
  health_insurance_cash_rate_percent: 'Eb. pénzbeli járulék (%)',
  labor_market_contribution_rate_percent: 'Munkaerő-piaci járulék (%)',
  szocho_rate_percent: 'Szocho-rate (%)',
  family_allowance_per_eligible_child_1: 'Családi kedv. (1 gyerm.)',
  family_allowance_per_eligible_child_2: 'Családi kedv. (2 gyerm.)',
  family_allowance_per_eligible_child_3plus: 'Családi kedv. (3+ gyerm.)',
  newlywed_tax_credit_monthly: 'Első házasok kedv.',
  severely_disabled_tax_credit_monthly: 'Személyi kedv. (súlyos fog.)',
  young_under_25_tax_exempt_cap_monthly: '25 év alatti fiatalok cap',
  young_mother_under_30_tax_exempt_cap_monthly: '30 év alatti anyák cap',
  mother_of_four_tax_credit_cap_monthly: 'NÉTAK (4+ gyerm. anyák) cap',
  mother_of_two_tax_credit_cap_monthly: '2 gyerm. anyák cap',
  mother_of_three_tax_credit_cap_monthly: '3 gyerm. anyák cap',
  motherly_yearly_szocho_cap: 'Anyák éves szocho-cap',
  vht_net_exempt_limit: 'Vht. nettó mentesített határ',
  efo_kozteher_mezogazd_1_120_pct: 'EFO mezőgazd. 1-120 közteher %',
  efo_kozteher_mezogazd_121_210_pct: 'EFO mezőgazd. 121-210 közteher %',
  efo_kozteher_turisztikai_pct: 'EFO turisztikai közteher %',
  efo_kozteher_alkalmi_pct: 'EFO alkalmi közteher %',
  efo_kozteher_filmipari_pct: 'EFO filmipari közteher %',
  efo_daily_exempt_cap_unskilled: 'EFO mentesített keret (szakképz. nélkül)',
  efo_daily_exempt_cap_skilled: 'EFO mentesített keret (szakképz.)',
  efo_yearly_max_days_mezogazd: 'EFO mezőgazd. éves napkorlát',
  efo_yearly_max_days_turisztikai: 'EFO turisztikai éves napkorlát',
  efo_yearly_max_days_alkalmi: 'EFO alkalmi éves napkorlát',
  rounding_unit: 'Kerekítési egység',
  standard_monthly_workhours: 'Havi standard munkaóra',
};

export default function TaxConstantsPage() {
  const toast = useToast();
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<TaxConstant[]>([]);
  const [year, setYear] = useState(new Date().getFullYear());
  const [month, setMonth] = useState(new Date().getMonth() + 1);

  // Modal state
  const [editing, setEditing] = useState<TaxConstant | null>(null);
  const [newValue, setNewValue] = useState('');
  const [reason, setReason] = useState('');
  const [saving, setSaving] = useState(false);

  // Reset confirmation
  const [resetting, setResetting] = useState<TaxConstant | null>(null);
  const [clearReason, setClearReason] = useState('');

  function load() {
    setLoading(true);
    fetch(`/api/proxy/v1/tax-constants/${year}/${month}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((json) => setData(Array.isArray(json) ? json : (json.items ?? [])))
      .catch((err) => {
        toast.error('Nem sikerült betölteni: ' + err.message);
        setData([]);
      })
      .finally(() => setLoading(false));
  }

  useEffect(load, [year, month]);

  async function saveOverride() {
    if (!editing) return;
    if (!reason || reason.trim().length < 10) {
      toast.error('Az indoklás legalább 10 karakter — auditálva van.');
      return;
    }
    if (!newValue || isNaN(Number(newValue))) {
      toast.error('Érvényes számérték szükséges.');
      return;
    }
    setSaving(true);
    try {
      const res = await fetch('/api/proxy/v1/tax-constants', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind: editing.kind,
          valid_from: editing.valid_from,
          valid_to: editing.valid_to,
          value_numeric: newValue,
          reason: reason.trim(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      toast.success('Felülírás mentve. Auditálva.');
      setEditing(null);
      setReason('');
      setNewValue('');
      load();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      toast.error('Felülírás-mentés hiba: ' + msg);
    } finally {
      setSaving(false);
    }
  }

  async function confirmReset() {
    if (!resetting) return;
    if (!clearReason || clearReason.trim().length < 10) {
      toast.error('A reset indoka legalább 10 karakter.');
      return;
    }
    setSaving(true);
    try {
      const res = await fetch('/api/proxy/v1/tax-constants', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind: resetting.kind,
          valid_from: resetting.valid_from,
          cleared_reason: clearReason.trim(),
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      toast.success('Visszaállítva a rendszer-default-ra. Auditálva.');
      setResetting(null);
      setClearReason('');
      load();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      toast.error('Reset-hiba: ' + msg);
    } finally {
      setSaving(false);
    }
  }

  function startEdit(c: TaxConstant) {
    setEditing(c);
    setNewValue(c.effective_value);
    setReason('');
  }

  return (
    <div>
      <PageHeader
        breadcrumb="ADMINISZTRÁCIÓ › BEÁLLÍTÁSOK"
        title="Adózási konstansok"
        description="A rendszer által használt magyar bérszámfejtő-paraméterek. A hivatalos default-okat manuálisan felülírható — minden módosítás auditálva, a helyességéért a felhasználó vállal felelősséget."
        actions={
          <div className="flex items-center gap-2">
            <Input
              type="number"
              value={year}
              onChange={(e) => setYear(Number(e.target.value))}
              className="w-24"
            />
            <Input
              type="number"
              value={month}
              onChange={(e) => setMonth(Number(e.target.value))}
              min={1}
              max={12}
              className="w-16"
            />
          </div>
        }
      />

      {/* Felelősség-figyelmeztető banner */}
      <Card className="mb-4 border-l-4 border-amber-500 bg-amber-50">
        <div className="flex gap-3">
          <Shield className="text-amber-600 shrink-0 mt-0.5" size={20} />
          <div className="text-sm">
            <strong className="text-amber-900">Felelősség-megosztás:</strong>{' '}
            A rendszer hivatalos magyar bérszámfejtő-defaultokat tölt be a friss
            jogszabály-szöveg alapján. Ha egy érték a tényleges hatályos jogszabályhoz
            képest téves vagy egy jogszabály-változás még nem került frissítésre,
            felülírhatja a táblázatból. A felülírt értékkel kiszámolt bérek
            helyességéért <strong>a felülíró felhasználó</strong> vállal felelősséget
            (minden módosítás auditálva).
          </div>
        </div>
      </Card>

      <Card>
        {loading ? (
          <div className="py-12 text-center text-text-secondary">Betöltés…</div>
        ) : data.length === 0 ? (
          <div className="py-12 text-center text-text-secondary">
            Nincs hatályos érték erre az időszakra.
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left border-b border-border">
                <th className="pb-2 pr-4">Konstans</th>
                <th className="pb-2 pr-4">Rendszer-default</th>
                <th className="pb-2 pr-4">Hatályos érték</th>
                <th className="pb-2 pr-4">Indok / forrás</th>
                <th className="pb-2 pr-4 text-right">Műveletek</th>
              </tr>
            </thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.kind} className="border-b border-border last:border-0">
                  <td className="py-3 pr-4">
                    <div className="font-medium">{KIND_LABELS[c.kind] ?? c.kind}</div>
                    <div className="text-xs text-text-secondary font-mono">{c.kind}</div>
                  </td>
                  <td className="py-3 pr-4 font-mono">{c.system_default_value}</td>
                  <td className="py-3 pr-4">
                    <span className={`font-mono ${c.is_overridden ? 'text-red-600 font-semibold' : ''}`}>
                      {c.effective_value}
                    </span>
                    {c.is_overridden && (
                      <span className="ml-2 px-2 py-0.5 text-xs bg-amber-100 text-amber-800 rounded">
                        FELÜLÍRVA
                      </span>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-xs text-text-secondary max-w-md">
                    {c.is_overridden ? (
                      <>
                        <div className="line-clamp-2">{c.override_reason}</div>
                        <div className="text-[10px] mt-1">
                          {c.override_created_by_email} · {c.override_created_at?.slice(0, 16)}
                        </div>
                      </>
                    ) : (
                      <span className="text-text-secondary/60">hivatalos default</span>
                    )}
                  </td>
                  <td className="py-3 pr-4 text-right">
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => startEdit(c)}
                      title="Felülírás"
                    >
                      <Edit2 size={14} />
                    </Button>
                    {c.is_overridden && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => { setResetting(c); setClearReason(''); }}
                        title="Vissza a rendszer-default-ra"
                      >
                        <RotateCcw size={14} />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {/* Felülírás-modál */}
      <Modal
        open={!!editing}
        onClose={() => { setEditing(null); setReason(''); setNewValue(''); }}
        title={editing ? `Felülírás: ${KIND_LABELS[editing.kind] ?? editing.kind}` : ''}
        description="A felülírt érték helyességéért a felhasználó vállal felelősséget."
        footer={
          <>
            <Button variant="ghost" onClick={() => { setEditing(null); setReason(''); }}>
              Mégse
            </Button>
            <Button onClick={saveOverride} disabled={saving}>
              {saving ? 'Mentés…' : 'Felülírás mentése'}
            </Button>
          </>
        }
      >
        {editing && (
          <div className="space-y-4">
            <div className="p-3 bg-amber-50 rounded text-sm flex gap-2">
              <AlertTriangle size={16} className="text-amber-600 shrink-0 mt-0.5" />
              <div>
                <strong>Auditálva:</strong> a felülírás-esemény (név, időpont, indok)
                permanensen tárolódik. A "Reset-to-default" gombbal bármikor
                visszaállítható.
              </div>
            </div>
            <div>
              <div className="text-sm text-text-secondary">Rendszer-default érték:</div>
              <div className="font-mono text-base">{editing.system_default_value}</div>
            </div>
            <Input
              label="Új érték *"
              type="number"
              step="0.000001"
              value={newValue}
              onChange={(e) => setNewValue(e.target.value)}
              required
            />
            <Textarea
              label="Felülírás indoka * (min. 10 karakter, auditálva)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              rows={4}
              placeholder="Pl. „NAV 2026.05.20 tájékoztatás szerint az új minimálbér 330 000 Ft. Forrás: …"
              required
            />
          </div>
        )}
      </Modal>

      {/* Reset-confirm */}
      <Modal
        open={!!resetting}
        onClose={() => { setResetting(null); setClearReason(''); }}
        title="Visszaállítás a rendszer-default-ra"
        description="A felülírást soft-delete-eljük (audit-trail megőrzve). A bérszámfejtés a rendszer-default-ra vált vissza."
        footer={
          <>
            <Button variant="ghost" onClick={() => setResetting(null)}>Mégse</Button>
            <Button variant="danger" onClick={confirmReset} disabled={saving}>
              {saving ? 'Reset…' : 'Reset megerősítése'}
            </Button>
          </>
        }
      >
        {resetting && (
          <Textarea
            label="A reset indoka * (min. 10 karakter, auditálva)"
            value={clearReason}
            onChange={(e) => setClearReason(e.target.value)}
            rows={3}
            placeholder="Pl. „A korábbi override-ot tévesen állítottam be, visszaállítok"
            required
          />
        )}
      </Modal>
    </div>
  );
}
