/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{vue,js,ts}'],
  theme: {
    extend: {
      colors: {
        teal: {
          50: '#E1F5EE',
          100: '#C2EBD9',
          500: '#1D9E75',
          600: '#178A64',
          700: '#0F6E56',
          900: '#085041',
        },
        amber: {
          50: '#FAEEDA',
          500: '#BA7517',
          700: '#7A5A0F',
        },
        blue: {
          50: '#E6F1FB',
          500: '#378ADD',
          700: '#185FA5',
        },
        red: {
          50: '#FAECE7',
          500: '#D85A30',
          700: '#993C1D',
        },
      },
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui', '-apple-system', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
