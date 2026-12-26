import { defineConfig, devices } from '@playwright/test'

// Tester mot den byggda frontend-imagen i nginx (CI-jobbet nginx), där nginx.conf-mallen faktiskt används.
// Besöksstatistiken (#242) och delningstaggarna (#305) läggs in av nginx och syns därför inte mot Vite. Containrarna
// startas av CI-jobbet, och adresserna kommer från miljövariablerna NGINX_*. Ingen backend körs: /api-anropen får 502, utom i
// testet av inloggningsgränsen, där en enkel nginx svarar med X-Forwarded-For.
export default defineConfig({
  testDir: 'e2e-nginx',
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: { trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
