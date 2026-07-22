/**
 * Cross-platform key-value storage. Native-en a Capacitor Preferences plugint
 * használja (titkosított Android KeyStore / iOS Keychain), web-en localStorage-ot.
 */
import { Preferences } from '@capacitor/preferences';

export const storage = {
  async get(key: string): Promise<string | null> {
    const { value } = await Preferences.get({ key });
    return value;
  },

  async set(key: string, value: string): Promise<void> {
    await Preferences.set({ key, value });
  },

  async remove(key: string): Promise<void> {
    await Preferences.remove({ key });
  },

  async clear(): Promise<void> {
    await Preferences.clear();
  },
};
