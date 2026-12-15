import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/app/**/*.{ts,tsx}",
    "./src/components/**/*.{ts,tsx}",
    "./src/features/**/*.{ts,tsx}",
    "./src/lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bakery: {
          bg: "#FAF8F5",
          surface: "#FFFFFF",
          border: "#E7E2D8",
          ink: "#1C1917",
          muted: "#57534E",
          amber: "#B45309",
          "amber-hover": "#92400E",
          emerald: "#047857",
          crimson: "#BE123C",
          wheat: "#FEF3C7",
        },
      },
      fontFamily: {
        sans: ["var(--font-sans)", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Georgia", "serif"],
        mono: ["var(--font-mono)", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(28, 25, 23, 0.05), 0 4px 16px rgba(28, 25, 23, 0.04)",
      },
    },
  },
  plugins: [],
};

export default config;
