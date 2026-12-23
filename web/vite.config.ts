import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: 'dist',
    // The map library is most of the page and is only loaded with a map. It cannot be cut any smaller.
    chunkSizeWarningLimit: 1200,
  },
  server: { proxy: { '/api': 'http://127.0.0.1:8150' } },
  test: { include: ['src/**/*.test.ts'] },
});
