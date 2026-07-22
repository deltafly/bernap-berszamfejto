'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import {
  LayoutDashboard, Users, CalendarDays, Wallet, FileText, Building2,
  Settings, LogOut, ClipboardList, MapPin, CalendarRange, Gift,
  Banknote, BarChart3, FolderTree, Activity, Shield, Calculator,
} from 'lucide-react';
import { logoutAction } from '@/lib/actions';

const NAV_GROUPS: Array<{
  label: string;
  items: Array<{ href: string; label: string; icon: React.ComponentType<{ size?: number }>; badge?: boolean }>;
}> = [
  {
    label: 'Áttekintés',
    items: [
      { href: '/dashboard', label: 'Főoldal', icon: LayoutDashboard },
      { href: '/dashboard/cockpit', label: 'Havi vezérlőpult', icon: Activity },
      { href: '/dashboard/consolidation', label: 'Cégcsoport-összegzés', icon: BarChart3 },
    ],
  },
  {
    label: 'Bérszámfejtés',
    items: [
      { href: '/dashboard/payroll', label: 'Havi számfejtés', icon: Wallet },
      { href: '/dashboard/nav', label: 'NAV-export', icon: FileText },
      { href: '/dashboard/cafeteria', label: 'Cafeteria', icon: Gift },
      { href: '/dashboard/wage-advance', label: 'Bérelőlegek', icon: Banknote },
      { href: '/dashboard/calculators', label: 'Kalkulátorok', icon: Calculator },
    ],
  },
  {
    label: 'Munkaügy',
    items: [
      { href: '/dashboard/employees', label: 'Dolgozók', icon: Users },
      { href: '/dashboard/companies', label: 'Cégek', icon: Building2 },
      { href: '/dashboard/time-off', label: 'Szabadság', icon: CalendarDays, badge: true },
      { href: '/dashboard/timesheet', label: 'Jelenléti ív', icon: ClipboardList },
    ],
  },
  {
    label: 'Munkahely & beosztás',
    items: [
      { href: '/dashboard/work-locations', label: 'Munkahelyek', icon: MapPin },
      { href: '/dashboard/rota', label: 'Beosztás', icon: CalendarRange },
    ],
  },
  {
    label: 'Adminisztráció',
    items: [
      { href: '/dashboard/documents', label: 'HR-dokumentumok', icon: FolderTree },
      { href: '/dashboard/settings/tax-constants', label: 'Adózási konstansok', icon: Shield },
      { href: '/dashboard/settings', label: 'Beállítások', icon: Settings },
    ],
  },
];

interface SidebarProps {
  tenantName: string;
  tenantId: string;
  displayName?: string;
}

export function Sidebar({ tenantName, tenantId, displayName }: SidebarProps) {
  const pathname = usePathname();
  const tenantIdShort = tenantId.slice(0, 8);

  return (
    <aside className="w-64 shrink-0 border-r border-border bg-bg-elevated flex flex-col h-screen sticky top-0 overflow-y-auto">
      <div className="px-5 py-5 border-b border-border">
        <div className="eyebrow mb-1">BÉRSZÁMFEJTŐ</div>
        <div className="font-semibold tracking-tight truncate" title={tenantName}>{tenantName}</div>
        <div className="text-xs text-text-tertiary mt-0.5 font-mono">tenant: {tenantIdShort}</div>
        {displayName && (
          <div className="text-xs text-text-secondary mt-2 truncate">{displayName}</div>
        )}
      </div>

      <nav className="flex-1 p-3 flex flex-col gap-4">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <div className="eyebrow px-3 mb-1.5">{group.label}</div>
            <div className="flex flex-col gap-0.5">
              {group.items.map(({ href, label, icon: Icon, badge }) => {
                const active = pathname === href || (href !== '/dashboard' && pathname.startsWith(href));
                return (
                  <Link
                    key={href}
                    href={href}
                    className={cn(
                      'flex items-center gap-3 px-3 py-2 rounded-md text-sm transition',
                      active
                        ? 'bg-accent/10 text-accent border-l-2 border-accent'
                        : 'text-text-secondary hover:bg-bg-hover hover:text-text-primary'
                    )}
                  >
                    <Icon size={16} />
                    <span>{label}</span>
                    {badge && (
                      <span className="ml-auto bg-accent/15 text-accent text-[10px] font-mono font-bold px-1.5 py-0.5 rounded">
                        ●
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>

      <div className="p-3 border-t border-border">
        <form action={logoutAction}>
          <button
            type="submit"
            className="w-full flex items-center gap-3 px-3 py-2 rounded-md text-sm text-text-secondary hover:bg-bg-hover hover:text-danger transition"
          >
            <LogOut size={16} />
            <span>Kijelentkezés</span>
          </button>
        </form>
      </div>
    </aside>
  );
}
