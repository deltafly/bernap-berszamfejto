/**
 * Helymeghatározás és haptic feedback.
 */
import { Geolocation } from '@capacitor/geolocation';
import { Haptics, ImpactStyle, NotificationType } from '@capacitor/haptics';
import { Capacitor } from '@capacitor/core';

export interface Coords {
  lat: number;
  lng: number;
  accuracy: number;
}

export async function getCurrentPosition(): Promise<Coords | null> {
  if (!Capacitor.isNativePlatform()) {
    // Web fallback használja a Geolocation API-t
    return new Promise((resolve) => {
      if (!navigator.geolocation) return resolve(null);
      navigator.geolocation.getCurrentPosition(
        (pos) => resolve({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy }),
        () => resolve(null),
        { enableHighAccuracy: false, timeout: 5000 }
      );
    });
  }

  try {
    const { coords } = await Geolocation.getCurrentPosition({
      enableHighAccuracy: false,
      timeout: 5000,
    });
    return { lat: coords.latitude, lng: coords.longitude, accuracy: coords.accuracy };
  } catch {
    return null;
  }
}

export async function tapFeedback(): Promise<void> {
  if (!Capacitor.isNativePlatform()) return;
  try {
    await Haptics.impact({ style: ImpactStyle.Medium });
  } catch {}
}

export async function successFeedback(): Promise<void> {
  if (!Capacitor.isNativePlatform()) return;
  try {
    await Haptics.notification({ type: NotificationType.Success });
  } catch {}
}

export async function errorFeedback(): Promise<void> {
  if (!Capacitor.isNativePlatform()) return;
  try {
    await Haptics.notification({ type: NotificationType.Error });
  } catch {}
}
