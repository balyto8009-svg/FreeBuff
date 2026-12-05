import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// El renderer se sirve desde file:// en producción, por eso base './'.
export default defineConfig({
  base: './',
  plugins: [react()],
  server: { port: 5273, strictPort: true },
  build: { outDir: 'dist', emptyOutDir: true, target: 'chrome128' },
  test: {
    environment: 'node',
    include: ['tests/**/*.test.js'],
  },
});
