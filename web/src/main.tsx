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
import { createRoot, hydrateRoot } from 'react-dom/client'
import { App } from './App.tsx'

const root = document.getElementById('root')!
if (root.hasChildNodes()) hydrateRoot(root, <App />) // the home page, built ahead by prerender.mjs
else createRoot(root).render(<App />)
