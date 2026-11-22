const { defineConfig } = require('@playwright/test');

module.exports = defineConfig({
  testMatch: '**/warehouse.spec.js',
  workers: 1,
  timeout: 60000,
  outputDir: '/artifacts/test-results',
  reporter: [
    ['list'],
    ['html', { outputFolder: '/artifacts/report', open: 'never' }],
    ['json', { outputFile: '/artifacts/results.json' }],
  ],
  use: {
    baseURL: process.env.E2E_URL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
});
