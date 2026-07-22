import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'hu.berszamfejto.mobile',
  appName: 'Bérszámfejtő',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
  },
  plugins: {
    StatusBar: {
      backgroundColor: '#0a0b0d',
      style: 'DARK',
    },
  },
};

export default config;
