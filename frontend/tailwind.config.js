export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Bricolage Grotesque"', 'system-ui', 'sans-serif'],
        sans: ['"Plus Jakarta Sans"', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      colors: {
        canopy: '#0B2A22',
        jade: {
          DEFAULT: '#0E7A56',
          bright: '#1FB881',
          soft: '#E6F5EE',
        },
        stream: {
          DEFAULT: '#1A6B8A',
          soft: '#E7F2F7',
        },
        sunlit: {
          DEFAULT: '#C87A1A',
          soft: '#FDF3E6',
        },
        terracotta: '#B84434',
      },
    },
  },
  plugins: [],
}
