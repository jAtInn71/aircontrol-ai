import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { createLogger, defineConfig } from 'vite';

const api = 'http://127.0.0.1:8010';

// Closing or refreshing the browser tab ends the live connection. That is normal, so do not log it.
const logger = createLogger();
const logError = logger.error;
logger.error = (message, options) => {
    const code = (options?.error as NodeJS.ErrnoException | undefined)?.code;
    if (message.includes('ws proxy') && (code === 'EPIPE' || code === 'ECONNRESET')) return;
    logError(message, options);
};

export default defineConfig({
    customLogger: logger,
    plugins: [react(), tailwindcss()],
    server: {
        host: '127.0.0.1',
        port: 5173,
        strictPort: true,
        proxy: { '/api': api, '/ws': { target: api, ws: true } }
    }
});
