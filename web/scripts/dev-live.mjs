// `npm run dev:live`: the site and the live-data endpoint together, so "Load
// live data" works on localhost. Serves ../api/market.py's handler (the same
// class Vercel runs) with Python's http.server on API_PORT, and runs Vite,
// which proxies /api there (vite.config.ts). Python is ../.venv/bin/python when
// it exists, else python3; it needs ../requirements.txt installed.

import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const web = join(dirname(fileURLToPath(import.meta.url)), '..')
const root = join(web, '..')
const venvPython = join(root, '.venv', 'bin', 'python')
const python = existsSync(venvPython) ? venvPython : 'python3'
const port = process.env.API_PORT ?? '8790'

// Loaded by path under the name Vercel gives it, so `import market` inside
// data.py still finds scripts/market.py
const serve = `
import importlib.util, sys
from http.server import HTTPServer
spec = importlib.util.spec_from_file_location("api.market", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)
server = HTTPServer(("127.0.0.1", int(sys.argv[2])), mod.handler)
print(f"api: /api/market on http://127.0.0.1:{sys.argv[2]}", flush=True)
try:
    server.serve_forever()
except KeyboardInterrupt:
    pass
`

const kids = [
  spawn(python, ['-c', serve, join(root, 'api', 'market.py'), port], { stdio: 'inherit' }),
  spawn(process.execPath, [join(web, 'node_modules', 'vite', 'bin', 'vite.js')], {
    stdio: 'inherit',
    cwd: web,
    env: { ...process.env, API_PORT: port },
  }),
]

// When either one stops, stop the other
let stopping = false
const stop = (code) => {
  if (stopping) return
  stopping = true
  process.exitCode = code ?? 0
  for (const k of kids) if (k.exitCode === null && k.signalCode === null) k.kill('SIGTERM')
}
kids[0].on('error', (e) => {
  console.error(`api: couldn't start ${python}: ${e.message}`)
  stop(1)
})
kids[0].on('exit', (code) => {
  if (!stopping) console.error(`api: stopped (exit ${code}). Is ../requirements.txt installed for ${python}?`)
  stop(code)
})
kids[1].on('exit', (code) => stop(code))
process.on('SIGINT', () => stop(0))
process.on('SIGTERM', () => stop(0))
