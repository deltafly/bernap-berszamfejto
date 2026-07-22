/**
 * QR-kód olvasása. Native: @capacitor-mlkit/barcode-scanning (Google ML Kit).
 * Webes preview-ban: nincs natív scanner — manuális beíró fallback.
 */
import { BarcodeScanner, BarcodeFormat } from '@capacitor-mlkit/barcode-scanning';
import { Capacitor } from '@capacitor/core';

export async function scanQr(): Promise<string | null> {
  if (!Capacitor.isNativePlatform()) {
    // Web fallback: prompt
    const code = window.prompt('QR-kód tartalma (manuális):');
    return code && code.trim() ? code.trim() : null;
  }

  try {
    const result = await BarcodeScanner.scan({
      formats: [BarcodeFormat.QrCode],
    });
    if (result.barcodes.length === 0) return null;
    return result.barcodes[0].rawValue;
  } catch (err) {
    console.error('QR scan failed', err);
    return null;
  }
}

export async function checkPermissions(): Promise<boolean> {
  if (!Capacitor.isNativePlatform()) return true;
  const { camera } = await BarcodeScanner.checkPermissions();
  return camera === 'granted';
}

export async function requestPermissions(): Promise<boolean> {
  if (!Capacitor.isNativePlatform()) return true;
  const { camera } = await BarcodeScanner.requestPermissions();
  return camera === 'granted';
}
