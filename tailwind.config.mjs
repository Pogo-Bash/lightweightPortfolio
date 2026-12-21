/** @type {import('tailwindcss').Config} */

// Catppuccin, as CSS variables (space-separated RGB) so Mocha and Latte share one set of class names.
// Values live in src/styles/global.css (:root = Mocha, [data-theme="latte"] = Latte).
const names = [
  "base", "mantle", "crust",
  "surface0", "surface1", "surface2",
  "overlay0", "overlay1", "overlay2",
  "text", "subtext0", "subtext1",
  "mauve", "lavender", "blue", "sapphire", "sky", "teal", "green",
  "yellow", "peach", "maroon", "red", "pink", "flamingo", "rosewater",
];
const colors = Object.fromEntries(names.map((n) => [n, `rgb(var(--ctp-${n}) / <alpha-value>)`]));

export default {
  content: ["./src/**/*.{astro,html,js,md,mdx,ts}"],
  theme: {
    extend: {
      colors,
      fontFamily: {
        display: ['"Instrument Serif"', "Georgia", "serif"],
        sans: ['"Inter Variable"', "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ['"JetBrains Mono Variable"', '"JetBrains Mono"', "ui-monospace", "monospace"],
      },
    },
  },
  plugins: [],
};
