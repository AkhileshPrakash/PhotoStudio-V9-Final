import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const devHost = process.env.VITE_DEV_HOST?.trim() || '127.0.0.1';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: devHost,
    port: 3000,
  },
  preview: {
    host: devHost,
    port: 3000,
  },
});
