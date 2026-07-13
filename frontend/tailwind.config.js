/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        editor: {
          bg: '#f7f3ea',
          surface: '#fffaf0',
          border: '#ded7ca',
          accent: '#b65f3a',
          'accent-hover': '#94472a',
          text: '#2b2926',
          'text-muted': '#756f66',
          danger: '#c24135',
          success: '#28785f',
          warning: '#b97816',
          'word-hover': 'rgba(182, 95, 58, 0.12)',
          'word-selected': 'rgba(182, 95, 58, 0.24)',
          'word-deleted': 'rgba(194, 65, 53, 0.16)',
          'word-filler': 'rgba(185, 120, 22, 0.18)',
        },
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
    },
  },
  plugins: [],
};
