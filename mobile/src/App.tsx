import { useEffect, useState } from 'react';
import { LoginPage } from './pages/LoginPage';
import { ClockPage } from './pages/ClockPage';
import { TimeOffPage } from './pages/TimeOffPage';
import { getToken } from './lib/api';
import { startAutoSync } from './lib/offline';

type AuthState = 'loading' | 'unauthed' | 'authed';
type View = 'clock' | 'timeoff';

export default function App() {
  const [auth, setAuth] = useState<AuthState>('loading');
  const [view, setView] = useState<View>('clock');

  useEffect(() => {
    (async () => {
      const token = await getToken();
      setAuth(token ? 'authed' : 'unauthed');
    })();

    // Network-state listener: amikor visszajön a net, sync-eljük a queue-t
    startAutoSync(() => {
      // banner-feedback a ClockPage-ben kezeljük
    });
  }, []);

  if (auth === 'loading') {
    return (
      <div className="screen">
        <div className="screen-body" style={{ justifyContent: 'center', alignItems: 'center' }}>
          <div className="eyebrow">BÉRSZÁMFEJTŐ</div>
        </div>
      </div>
    );
  }

  if (auth === 'unauthed') {
    return <LoginPage onLoggedIn={() => { setView('clock'); setAuth('authed'); }} />;
  }

  const handleLoggedOut = () => { setView('clock'); setAuth('unauthed'); };

  if (view === 'timeoff') {
    return <TimeOffPage onBack={() => setView('clock')} onLoggedOut={handleLoggedOut} />;
  }

  return (
    <ClockPage
      onLoggedOut={handleLoggedOut}
      onOpenTimeOff={() => setView('timeoff')}
    />
  );
}
