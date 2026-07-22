'use server';

import { revalidatePath } from 'next/cache';
import { getToken } from '@/lib/auth';
import { apiServerFetch } from '@/lib/api';

export async function decideTimeOffAction(
  requestId: string,
  decision: 'approved' | 'rejected',
): Promise<void> {
  const token = await getToken();
  await apiServerFetch(`/v1/time-off-requests/${requestId}/decide`, token, {
    method: 'POST',
    body: JSON.stringify({ state: decision }),
  });
  revalidatePath('/dashboard/time-off');
  revalidatePath('/dashboard');
}
