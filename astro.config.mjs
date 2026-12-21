import { defineConfig } from "astro/config";
import tailwind from "@astrojs/tailwind";

export default defineConfig({
  site: "https://swapdoesbioandis-a.dev",
  integrations: [tailwind()],
  output: "static",
  markdown: {
    shikiConfig: {
      // both themes are emitted as CSS variables; global.css picks one per site theme
      themes: { dark: "catppuccin-mocha", light: "catppuccin-latte" },
      defaultColor: false,
    },
  },
});
