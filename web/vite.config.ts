import fs from 'node:fs'
import path from 'node:path'
import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

function serveLocalState(): Plugin {
  return {
    name: 'serve-local-state',
    configureServer(server) {
      server.middlewares.use('/data', (req, res, next) => {
        const name = req.url?.replace(/^\/+/, '').split('?')[0]
        if (name !== 'catalog.json' && name !== 'status.json') return next()
        const file = path.resolve(__dirname, '../state', name)
        if (!fs.existsSync(file)) return next()
        res.setHeader('Content-Type', 'application/json; charset=utf-8')
        fs.createReadStream(file).pipe(res)
      })
    },
  }
}

export default defineConfig({
  base: './',
  plugins: [react(), tailwindcss(), serveLocalState()],
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
