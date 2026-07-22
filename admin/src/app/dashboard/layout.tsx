import { redirect } from 'next/navigation';
import { getToken } from '@/lib/auth';
import { getMe } from '@/lib/me';
import { Sidebar } from '@/components/sidebar';

export default async function DashboardLayout({ children }: { children: React.ReactNode }) {
  const token = await getToken();
  if (!token) redirect('/login');

  const me = await getMe();
  if (!me) redirect('/login');

  return (
    <div className="flex min-h-screen">
      <Sidebar
        tenantName={me.tenant_name}
        tenantId={me.tenant_id}
        displayName={me.display_name}
      />
      <main className="flex-1 overflow-x-hidden">
        {children}
      </main>
    </div>
  );
}
