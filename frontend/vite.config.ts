/// <reference types="vitest" />
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  // examples/policies/*.json (one level up) are bundled into the UI as starting points.
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8000' }, fs: { allow: ['..'] } },
  build: { outDir: 'dist', sourcemap: false, chunkSizeWarningLimit: 900 },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./tests/setup.ts'], globalSetup: ['./tests/globalSetup.ts'], testTimeout: 60000, hookTimeout: 60000, pool: 'forks', poolOptions: { forks: { singleFork: true } } },
});
