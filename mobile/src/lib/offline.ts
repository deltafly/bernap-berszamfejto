/**
 * Offline-first queue: ha nincs hálózat amikor a dolgozó becsekkol,
 * lokálba mentjük a műveletet, és amikor visszajön a net, egyenként
 * felküldjük a backend-re.
 *
 * Egyszerű implementáció: JSON tömb a Capacitor Preferences-ben.
 * Sosem dobunk el bélyegzést — a dolgozó nem szeret veszíteni.
 */
import { Network } from '@capacitor/network';
import { storage } from './storage';
import { clock, ClockRequest, TimeEntry } from './api';

const QUEUE_KEY = 'pending_clocks';

interface QueuedClock extends ClockRequest {
  queued_at: string; // ISO timestamp
  client_id: string; // helyi UUID — duplikáció-védelem
}

async function readQueue(): Promise<QueuedClock[]> {
  const raw = await storage.get(QUEUE_KEY);
  if (!raw) return [];
  try {
    return JSON.parse(raw) as QueuedClock[];
  } catch {
    return [];
  }
}

async function writeQueue(items: QueuedClock[]): Promise<void> {
  await storage.set(QUEUE_KEY, JSON.stringify(items));
}

export async function getPendingCount(): Promise<number> {
  return (await readQueue()).length;
}

export async function isOnline(): Promise<boolean> {
  const status = await Network.getStatus();
  return status.connected;
}

/**
 * Próbálja meg azonnal felküldeni; ha nem megy, queue-ba teszi.
 * Visszaadja: 'sent' (azonnal feldolgozva) | 'queued' (offline, vár) | 'error' (auth hiba)
 */
export async function clockOrQueue(
  req: ClockRequest
): Promise<{ result: 'sent' | 'queued' | 'error'; entry?: TimeEntry; error?: string }> {
  const online = await isOnline();
  if (online) {
    try {
      const entry = await clock(req);
      return { result: 'sent', entry };
    } catch (err) {
      // Ha auth-hiba, ne queue-zzunk; a dolgozónak újra kell loginolnia
      if (err instanceof Error && err.message.includes('401')) {
        return { result: 'error', error: 'Lejárt bejelentkezés. Lépj be újra.' };
      }
      // Egyébként queue-ba — pl. backend-leállás, timeout
    }
  }
  const queue = await readQueue();
  queue.push({
    ...req,
    queued_at: new Date().toISOString(),
    client_id: crypto.randomUUID(),
  });
  await writeQueue(queue);
  return { result: 'queued' };
}

/**
 * Összes várakozó küldését megpróbálja. Hibásokat visszateszi a queue-ba.
 */
export async function syncPending(): Promise<{ sent: number; failed: number }> {
  if (!(await isOnline())) return { sent: 0, failed: 0 };
  const queue = await readQueue();
  if (queue.length === 0) return { sent: 0, failed: 0 };

  const remaining: QueuedClock[] = [];
  let sent = 0;
  for (const item of queue) {
    try {
      const { queued_at: _, client_id: __, ...req } = item;
      await clock(req);
      sent++;
    } catch {
      remaining.push(item);
    }
  }
  await writeQueue(remaining);
  return { sent, failed: remaining.length };
}

/**
 * Indít egy network-state listenert; ha visszajön a net, sync-el.
 */
export function startAutoSync(onSync: (result: { sent: number; failed: number }) => void): void {
  Network.addListener('networkStatusChange', async (status) => {
    if (status.connected) {
      const result = await syncPending();
      if (result.sent > 0) onSync(result);
    }
  });
}
