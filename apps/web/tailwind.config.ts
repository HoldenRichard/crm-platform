import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: '#5E6AD2',
        destructive: '#E5484D',
        success: '#30A46C',
        warning: '#F76B15',
        surface: '#141414',
        sidebar: '#111111',
        page: '#0F0F0F',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}

export default config
