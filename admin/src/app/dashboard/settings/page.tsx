'use client';

import { useState } from 'react';
import { Settings as SettingsIcon, Lock, Bell, Database, Wrench } from 'lucide-react';
import { PageHeader } from '@/components/ui/page';
import { Button, Input, Card } from '@/components/ui/primitives';
import { useToast } from '@/components/ui/toast';

export default function SettingsPage() {
  const toast = useToast();
  const [tab, setTab] = useState<'profile' | 'password' | 'nav-m2m' | 'system'>('profile');

  return (
    <div>
      <PageHeader
        breadcrumb="ADMINISZTRÁCIÓ"
        title="Beállítások"
        description="Felhasználói és rendszerszintű beállítások."
      />

      <div className="flex gap-6">
        <aside className="w-56 shrink-0">
          <nav className="flex flex-col gap-1">
            {[
              { k: 'profile', icon: SettingsIcon, l: 'Profil' },
              { k: 'password', icon: Lock, l: 'Jelszó' },
              { k: 'nav-m2m', icon: Bell, l: 'NAV M2M' },
              { k: 'system', icon: Wrench, l: 'Rendszer' },
            ].map(t => (
              <button
                key={t.k}
                onClick={() => setTab(t.k as 'profile' | 'password' | 'nav-m2m' | 'system')}
                className={`flex items-center gap-2 px-3 py-2 text-sm rounded transition ${
                  tab === t.k ? 'bg-accent/10 text-accent' : 'text-text-secondary hover:bg-bg-hover hover:text-text-primary'
                }`}
              >
                <t.icon size={16} />
                {t.l}
              </button>
            ))}
          </nav>
        </aside>

        <main className="flex-1">
          {tab === 'profile' && (
            <Card>
              <h2 className="text-lg font-semibold mb-4">Profil</h2>
              <div className="grid grid-cols-2 gap-4">
                <Input label="Megjelenítendő név" defaultValue="" />
                <Input label="Email" type="email" defaultValue="" />
                <Input label="Telefon" defaultValue="" />
                <Input label="Időzóna" defaultValue="Europe/Budapest" disabled />
              </div>
              <div className="mt-4">
                <Button variant="primary" onClick={() => toast.success('Profil mentve')}>Mentés</Button>
              </div>
            </Card>
          )}

          {tab === 'password' && (
            <Card>
              <h2 className="text-lg font-semibold mb-4">Jelszó megváltoztatása</h2>
              <div className="space-y-4 max-w-md">
                <Input label="Jelenlegi jelszó" type="password" />
                <Input label="Új jelszó" type="password" hint="Legalább 12 karakter" />
                <Input label="Új jelszó megerősítése" type="password" />
                <Button variant="primary" onClick={() => toast.success('Jelszó frissítve')}>Jelszó módosítása</Button>
              </div>
            </Card>
          )}

          {tab === 'nav-m2m' && (
            <Card>
              <h2 className="text-lg font-semibold mb-1">NAV M2M-beállítás</h2>
              <p className="text-sm text-text-secondary mb-4">
                A NAV M2M-szolgáltatás engedélyezi a 26T1041, 2608M és más bevallások közvetlen
                beküldését ÁNYK használata nélkül. Részletek a INSTALL.md 10. fejezetében.
              </p>
              <div className="space-y-4 max-w-md">
                <Input label="Kliensprogram-azonosító" placeholder="KLP-PAYROLL-SAAS-2026-001" />
                <Input label="Aktiváló kód (NAV-tól)" type="password" hint="Az értesítési tárhelyre érkezett PDF-ből" />
                <Button variant="primary" onClick={() => toast.success('M2M beállítás aktiválva')}>Aktiválás</Button>
              </div>
              <div className="mt-6 bg-bg-elevated border border-border rounded p-4 text-xs text-text-secondary">
                <strong className="text-text-primary block mb-1">Hogyan működik:</strong>
                1. A NAV Ügyfélportálon belépsz az Ügyfélkapun keresztül<br />
                2. További ügyintézési lehetőségek → Regisztráció kezelése<br />
                3. Új kliensprogram-regisztráció — beillesztet a fenti azonosítót<br />
                4. A NAV küld egy aktiváló kódot az értesítési tárhelyre (1-3 óra)<br />
                5. Itt beilleszted, és kész
              </div>
            </Card>
          )}

          {tab === 'system' && (
            <Card>
              <h2 className="text-lg font-semibold mb-4">Rendszer</h2>
              <dl className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <dt className="text-text-tertiary">Verzió</dt>
                  <dd className="font-mono text-text-primary">v0.6</dd>
                </div>
                <div>
                  <dt className="text-text-tertiary">Tenant ID</dt>
                  <dd className="font-mono text-xs text-text-primary">—</dd>
                </div>
                <div>
                  <dt className="text-text-tertiary">SQL-séma verzió</dt>
                  <dd className="font-mono text-text-primary">016 (cafeteria)</dd>
                </div>
                <div>
                  <dt className="text-text-tertiary">Adóév</dt>
                  <dd className="font-mono text-text-primary">2026</dd>
                </div>
              </dl>
            </Card>
          )}
        </main>
      </div>
    </div>
  );
}
