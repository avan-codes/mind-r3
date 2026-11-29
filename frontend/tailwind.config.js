/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./main.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        transparent: 'transparent',
        current: 'currentColor',
        /* Premium editorial palette: warm ink, paper, bronze. No generic AI gradients. */
        ink: {
          primary: '#171513',
          secondary: '#57524c',
          muted: '#7a746a',
          inverted: '#ffffff',
        },
        paper: {
          base: '#f7f5f0',
          soft: '#f0ede3',
          white: '#ffffff',
        },
        border: {
          default: '#e7e2d8',
          dark: '#262320',
          hover: '#d9d2c4',
        },
        bronze: {
          50: '#f7f1e4',
          100: '#efe0c4',
          400: '#c5924a',
          500: '#9a6b2d',
          600: '#7a551f',
          900: '#453210',
        },
        bg: {
          light: '#f7f5f0',
          dark: '#0a0908',
          panel: '#ffffff',
          panelDark: '#131110',
        },
        success: '#4d7c4f',
        error: '#a33a2e',
      },
      fontFamily: {
        sans: ['Instrument Sans', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        serif: ['Literata', 'Georgia', 'Cambria', 'serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        xs: ['0.75rem', { lineHeight: '1.45' }],
        sm: ['0.875rem', { lineHeight: '1.5' }],
        base: ['1rem', { lineHeight: '1.6' }],
        lg: ['1.125rem', { lineHeight: '1.55' }],
        xl: ['1.25rem', { lineHeight: '1.5' }],
        '2xl': ['1.5rem', { lineHeight: '1.45' }],
        '3xl': ['1.875rem', { lineHeight: '1.35' }],
        '4xl': ['2.25rem', { lineHeight: '1.25' }],
        '5xl': ['3rem', { lineHeight: '1.15' }],
      },
      fontWeight: {
        regular: '400',
        medium: '500',
        semibold: '600',
        bold: '700',
      },
      borderRadius: {
        sm: '4px',
        md: '6px',
        lg: '8px',
      },
      spacing: {
        1: '0.25rem',
        2: '0.5rem',
        3: '0.75rem',
        4: '1rem',
        5: '1.25rem',
        6: '1.5rem',
        8: '2rem',
        10: '2.5rem',
        12: '3rem',
        16: '4rem',
        20: '5rem',
      },
    },
  },
  plugins: [],
};
