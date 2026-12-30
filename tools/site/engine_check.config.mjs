// Builds frontend/src/dev/engine.html, the page of tools/site/engine_test.py. The folder engine/ stands beside it.
import { fileURLToPath } from "node:url";

const source = fileURLToPath(new URL("../../frontend/src", import.meta.url));

export default {
  root: `${source}/dev`,
  base: "./",
  publicDir: false,
  resolve: { alias: { "@": source } },
  build: { target: "es2022", emptyOutDir: false, rollupOptions: { input: `${source}/dev/engine.html` } },
};
