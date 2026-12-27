import type { CapacitorConfig } from '@capacitor/cli';

// Android build of the same React app. The WebView serves the built `dist/`
// over http://localhost so it may call the dev backend on the laptop over plain
// HTTP on the LAN/hotspot (an https origin would block that as mixed content).
const config: CapacitorConfig = {
  appId: 'in.arogyasethu.medone',
  appName: 'Medone AI',
  webDir: 'dist',
  server: {
    androidScheme: 'http',
    cleartext: true,
  },
};

export default config;
