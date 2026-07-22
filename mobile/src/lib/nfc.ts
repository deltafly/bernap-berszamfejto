/**
 * NFC-tag olvasása.
 *
 * Capacitor 6-ra TÖBB NFC-plugin közül lehet választani — egyik sem
 * "hivatalos" (Capacitor team nem ad). Ajánlott:
 *   - capacitor-nfc-plugin (community, Android+iOS)
 *   - @capgo/capacitor-nfc
 *
 * Az iOS Core NFC API csak iPhone 7+ támogat NDEF-olvasást, és az alkalmazás
 * Apple Developer fiókba bejegyzett "NFC Tag Reading" capability-vel kell
 * publikálva legyen. Android: NFC sokkal szabadabb.
 *
 * TODO Phase 3: integráld a végleges plugin-t. Most csak a wrapper-szerződést
 * adjuk meg, az UI ezzel dolgozik, később mögé kerül a tényleges plugin.
 */
import { Capacitor } from '@capacitor/core';

export interface NfcReadResult {
  uid: string;          // hex string, pl. "04A3F2BB7C5081"
  payload?: string;     // ha NDEF-rekord, plain text
}

export async function readNfcTag(): Promise<NfcReadResult | null> {
  if (!Capacitor.isNativePlatform()) {
    // Web fallback: manual UID input
    const uid = window.prompt('NFC tag UID (hex, manuális teszthez):');
    if (!uid) return null;
    return { uid: uid.trim().toUpperCase() };
  }

  // TODO: tényleges Capacitor NFC plugin behívása
  // Példa (capacitor-nfc-plugin):
  //   import { Nfc } from 'capacitor-nfc-plugin';
  //   const tag = await Nfc.startScanning();
  //   return { uid: tag.id, payload: tag.records?.[0]?.payload };
  console.warn('NFC plugin nincs konfigurálva. Hozzá kell adni a végleges Capacitor NFC plugint.');
  return null;
}

export async function isNfcAvailable(): Promise<boolean> {
  if (!Capacitor.isNativePlatform()) return false;
  // TODO: a végleges plugin által biztosított képesség-ellenőrzés
  return true;
}
