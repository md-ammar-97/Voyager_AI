import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      // Design tokens from design_system.md §10.2
      colors: {
        'surface-white': '#FFFFFF',
        'surface-container': '#F5F0EB',
        'surface-carbon-overlay': '#1A1A1A',
        primary: '#000000',
        'on-surface': '#1A1A1A',
        'on-surface-variant': '#5C5C5C',
        'surface-fdf8f8': '#FDF8F8',
        'sage-safe': '#4A6741',
        'sage-muted': '#8FA887',
        'terracotta-alert': '#C84C32',
        'terracotta-muted': '#E8917C',
        outline: '#D4CFC9',
      },
      fontFamily: {
        serif: ['"Instrument Serif"', 'Georgia', 'serif'],
        sans: ['Inter', 'system-ui', 'sans-serif'],
        'mono-ui': ['"JetBrains Mono"', 'monospace'],
      },
      fontSize: {
        'headline-lg': ['3rem', { lineHeight: '1.1', fontWeight: '400' }],
        'headline-md': ['2rem', { lineHeight: '1.15', fontWeight: '400' }],
        'headline-sm': ['1.5rem', { lineHeight: '1.2', fontWeight: '400' }],
        'body-lg': ['1.125rem', { lineHeight: '1.6' }],
        'body-md': ['1rem', { lineHeight: '1.5' }],
        'body-sm': ['0.875rem', { lineHeight: '1.5' }],
        label: ['0.75rem', { lineHeight: '1.4', letterSpacing: '0.08em' }],
      },
      spacing: {
        'margin-mobile': '1.25rem',
        'margin-desktop': '3rem',
        gutter: '1.5rem',
      },
      animation: {
        extracting: 'extracting 1.5s ease-in-out infinite',
        shimmer: 'shimmer 1.5s ease-in-out infinite',
        'writing-pulse': 'writingPulse 2s ease-in-out infinite',
        'slide-in': 'slideIn 0.3s ease-in-out',
      },
      keyframes: {
        extracting: {
          '0%, 100%': { borderColor: 'rgba(0,0,0,0.2)' },
          '50%': { borderColor: 'rgba(0,0,0,1)' },
        },
        shimmer: {
          '0%': { opacity: '0.4' },
          '50%': { opacity: '0.8' },
          '100%': { opacity: '0.4' },
        },
        writingPulse: {
          '0%, 100%': { borderColor: 'rgba(0,0,0,0.15)' },
          '50%': { borderColor: 'rgba(0,0,0,0.6)' },
        },
        slideIn: {
          from: { transform: 'translateX(100%)' },
          to: { transform: 'translateX(0)' },
        },
      },
      boxShadow: {
        'flat-lift': '0 4px 12px rgba(0,0,0,0.08)',
        xl: '0 8px 24px rgba(0,0,0,0.12)',
      },
    },
  },
  plugins: [],
}

export default config
