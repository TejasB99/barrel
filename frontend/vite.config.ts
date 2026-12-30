import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

const server = process.env.BARREL_API ?? "http://127.0.0.1:8787";

/** The public site has no server. `tools/site/build_site.py` builds it with this setting, and gives the folder of its address with --base. */
const isSite = process.env.VITE_SNAPSHOT === "1";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { host: "127.0.0.1", port: 5173, strictPort: false, proxy: { "/api": server, "/geo": server } },
  build: { target: "es2022", chunkSizeWarningLimit: 1500, manifest: isSite },
});
