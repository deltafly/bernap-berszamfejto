import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        // Konzisztens a mobile-lal — egy márka
        bg: {
          deep: "#0a0b0d",
          elevated: "#131519",
          card: "#1a1d23",
          hover: "#222630",
        },
        border: {
          DEFAULT: "#2a2e36",
          strong: "#3a3f4a",
        },
        text: {
          primary: "#f0f2f5",
          secondary: "#9ba3b1",
          tertiary: "#5a6270",
          disabled: "#3a3f4a",
        },
        accent: {
          DEFAULT: "#ff6b1a",
          hover: "#ff8438",
          deep: "#d14a00",
          dim: "rgba(255, 107, 26, 0.12)",
        },
        success: "#10b981",
        warning: "#f59e0b",
        danger: "#dc2626",
      },
      fontFamily: {
        sans: ["IBM Plex Sans", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      letterSpacing: {
        "uber-wide": "0.16em",
      },
    },
  },
  plugins: [],
};

export default config;
