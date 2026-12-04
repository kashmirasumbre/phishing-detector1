/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#0A0E17",
          900: "#12172A",
          800: "#1A2138",
          700: "#262E4A",
        },
        danger: "#FF5D6C",
        safe: "#34E6B0",
        accent: "#6E8CFF",
      },
      fontFamily: {
        mono: ["SFMono-Regular", "Consolas", "Liberation Mono", "Menlo", "monospace"],
        sans: ["-apple-system", "BlinkMacSystemFont", "Segoe UI", "sans-serif"],
      },
    },
  },
  plugins: [],
};
