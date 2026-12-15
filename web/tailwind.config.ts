import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{js,ts,jsx,tsx,mdx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          900: "#0b1929",
          800: "#142b3c",
          700: "#1e3a4f",
        },
        teal: {
          700: "#0f766e",
          600: "#0d9488",
        },
      },
    },
  },
  plugins: [],
};

export default config;
