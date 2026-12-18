import { defineConfig, devices } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const frontendDir = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(frontendDir, '..')
const isWindows = process.platform === 'win32'
const venvPython = path.join(
  repoRoot,
  '.venv',
  isWindows ? 'Scripts' : 'bin',
  isWindows ? 'python.exe' : 'python',
)
const python =
  process.env.E2E_PYTHON ||
  (fs.existsSync(venvPython) ? venvPython : isWindows ? 'python' : 'python3')

if (!fs.existsSync(path.join(frontendDir, 'dist', 'index.html'))) {
  throw new Error('frontend/dist is missing. Run `pnpm build` before `pnpm e2e`.')
}

const dataDir = path.join(repoRoot, 'data', `e2e-${Date.now()}-${process.pid}`)
const env: Record<string, string> = {}
for (const [key, value] of Object.entries(process.env)) {
  if (value !== undefined) env[key] = value
}
env.DEVBRAIN_FORCE_STUB = '1'
env.DEVBRAIN_AUTO_SEED = '1'
env.DEVBRAIN_DATA_DIR = dataDir
env.DEVBRAIN_DB_PATH = path.join(dataDir, 'e2e.db')

export default defineConfig({
  testDir: './e2e',
  testMatch: /.*\.e2e\.ts$/,
  fullyParallel: false,
  workers: 1,
  forbidOnly: !!process.env.CI,
  retries: 0,
  timeout: 90_000,
  expect: {
    timeout: 15_000,
  },
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: 'http://127.0.0.1:8011',
    locale: 'zh-CN',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: {
    command: `"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 8011`,
    cwd: path.join(repoRoot, 'backend'),
    url: 'http://127.0.0.1:8011/api/health',
    reuseExistingServer: false,
    timeout: 120_000,
    env,
  },
})
