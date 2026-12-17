import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// O build vai para dentro do pacote Python (autowork/web/dist): o próprio `autowork painel` serve o front.
// OUT_DIR muda o destino (a imagem Docker do front usa ./dist).
const outDir = process.env.OUT_DIR || "../autowork/web/dist";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir, emptyOutDir: true, chunkSizeWarningLimit: 900 },
  server: {
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } },
  },
});
