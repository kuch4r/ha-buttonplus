import { defineConfig } from "vite";

export default defineConfig({
  build: {
    lib: {
      entry: "frontend-src/buttonplus-panel.ts",
      formats: ["es"],
      fileName: () => "buttonplus-panel.js",
    },
    outDir: "custom_components/buttonplus/frontend",
    emptyOutDir: true,
    sourcemap: false,
  },
});
