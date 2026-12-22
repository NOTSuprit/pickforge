import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["Bungee", "system-ui", "sans-serif"],
        sans: ["'Barlow Semi Condensed'", "system-ui", "sans-serif"],
      },
      boxShadow: {
        hard: "6px 6px 0 #07111f",
        hardSm: "3px 3px 0 #07111f",
      },
    },
  },
  plugins: [],
};

export default config;
