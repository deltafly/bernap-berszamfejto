/**
 * Felső sáv: idő, dolgozó neve, cég neve, jelenlegi clock-állapot.
 */
import { useEffect, useState } from 'react';

interface StatusBarProps {
  employeeName?: string;
  companyName?: string;
  isClockedIn?: boolean;
  pendingCount?: number;
}

function formatTime(d: Date): string {
  const hh = d.getHours().toString().padStart(2, '0');
  const mm = d.getMinutes().toString().padStart(2, '0');
  return `${hh}:${mm}`;
}

function formatDate(d: Date): string {
  const days = ['Vasárnap', 'Hétfő', 'Kedd', 'Szerda', 'Csütörtök', 'Péntek', 'Szombat'];
  return `${days[d.getDay()]} · ${d.getMonth() + 1}.${d.getDate()}.`;
}

export function StatusBar({ employeeName, companyName, isClockedIn, pendingCount = 0 }: StatusBarProps) {
  const [now, setNow] = useState(new Date());

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000 * 30);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="screen-header">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
        <span className="mono" style={{ fontSize: 14, color: 'var(--text-tertiary)' }}>
          {formatDate(now).toUpperCase()}
        </span>
        <span className="mono" style={{ fontSize: 18, fontWeight: 700 }}>
          {formatTime(now)}
        </span>
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div>
          {employeeName && (
            <div style={{ fontSize: 17, fontWeight: 600 }}>{employeeName}</div>
          )}
          {companyName && (
            <div className="caption" style={{ marginTop: 2 }}>{companyName}</div>
          )}
        </div>

        {typeof isClockedIn === 'boolean' && (
          <span className={`status-pill ${isClockedIn ? 'in' : 'out'}`}>
            {isClockedIn ? 'Bent vagy' : 'Nincs bent'}
          </span>
        )}
      </div>

      {pendingCount > 0 && (
        <div style={{ marginTop: 8 }}>
          <span className="status-pill" style={{ borderColor: 'var(--warning)', color: 'var(--warning)' }}>
            {pendingCount} várakozó bélyegzés
          </span>
        </div>
      )}
    </div>
  );
}
