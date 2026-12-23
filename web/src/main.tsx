import '@fontsource-variable/jetbrains-mono/wght.css'
import '@fontsource-variable/schibsted-grotesk/wght.css'
import '@fontsource/libre-caslon-display/latin-400.css'
import './styles/base.css'
import './styles/hero.css'
import './styles/demo.css'
import './styles/sections.css'
import './styles/report.css'
import './styles/check.css'
import './styles/footer.css'
import { createRoot } from 'react-dom/client'
import { App } from './App.tsx'

createRoot(document.getElementById('root')!).render(<App />)
