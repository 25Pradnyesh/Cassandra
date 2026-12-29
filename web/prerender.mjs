// Puts the finished home page into dist/index.html, so it shows before the script has loaded.
import { readFileSync, writeFileSync } from 'node:fs'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'
import { createServer } from 'vite'

globalThis.location = { hash: '' }
const vite = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error' })
const { App } = await vite.ssrLoadModule('/src/App.tsx')
const home = renderToString(createElement(App))
await vite.close()

const ROOT = '<div id="root"></div>'
const html = readFileSync('dist/index.html', 'utf8')
if (!html.includes(ROOT) || !home.includes('<h1>')) throw new Error('The home page could not be put into index.html.')
// In a template, so that the other pages do not download the pictures of this one.
writeFileSync('dist/index.html', html.replace(ROOT, () => `${ROOT}
    <template id="home">${home}</template>
    <script>if (!/^#\\/(report|check)/.test(location.hash)) root.append(home.content)</script>`))
