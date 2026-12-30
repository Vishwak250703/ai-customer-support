/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50:  '#eef5f0',
          100: '#d9eae0',
          200: '#b5d5c2',
          300: '#86b89b',
          400: '#529673',
          500: '#2f7354',
          600: '#1f5a41',
          700: '#1f4d3a',
          800: '#173b2d',
          900: '#14261d',
        },
      },
    },
  },
  plugins: [],
}
