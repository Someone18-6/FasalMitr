export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        leaf: { 50: '#F0F2F7', 100: '#DDE3EF', 200: '#BBC8E0', 500: '#657BAA', 600: '#485F91', 700: '#344A78' },
        soil: { 100: '#E7EEDC', 500: '#6D8A55', 700: '#47734C' },
        paper: '#FAF7F0',
        ink: '#2B3040',
      },
      fontFamily: {
        sans: ['"Noto Sans"', '"Noto Sans Devanagari"', '"Noto Sans Telugu"', '"Noto Sans Tamil"', '"Noto Sans Kannada"', '"Noto Sans Malayalam"', '"Noto Sans Gurmukhi"', 'sans-serif'],
        display: ['Fraunces', '"Noto Sans"', 'serif'],
      },
      boxShadow: {
        soft: '0 8px 30px rgba(52, 74, 120, .12)',
      },
    },
  },
  plugins: [],
}