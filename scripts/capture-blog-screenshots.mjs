import { mkdir } from 'node:fs/promises';
import { resolve } from 'node:path';
import { chromium } from 'playwright';

const appUrl = process.env.DRIFTWATCH_WEB_URL ?? 'http://127.0.0.1:5173';
const outputDir = resolve('blog-media');
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  deviceScaleFactor: 1,
  colorScheme: 'light',
});
const page = await context.newPage();
const pageErrors = [];
page.on('pageerror', (error) => pageErrors.push(error.message));

async function capture(name) {
  await page.screenshot({
    path: resolve(outputDir, `${name}.png`),
    fullPage: true,
    animations: 'disabled',
  });
}

try {
  await mkdir(outputDir, { recursive: true });
  await page.goto(appUrl, { waitUntil: 'networkidle' });
  await page.locator('.shell').waitFor({ state: 'visible', timeout: 30_000 });
  await page.locator('.onboarding-guide').waitFor({ state: 'visible', timeout: 30_000 });
  await capture('overview');

  await page.getByRole('button', { name: 'Intelligence feed' }).click();
  await page.locator('.finding-row').first().waitFor({ state: 'visible' });
  await page.locator('.finding-row').first().click();
  await page.locator('.detail-drawer').waitFor({ state: 'visible' });
  await capture('finding-detail');
  await page.locator('.drawer-top .icon-btn').click();

  await page.getByRole('button', { name: 'Dependencies' }).click();
  await page.getByText('Initiative dependencies').waitFor({ state: 'visible' });
  await capture('dependencies');

  await page.getByRole('button', { name: 'Decisions' }).click();
  await page.locator('.decision-record').first().waitFor({ state: 'visible', timeout: 30_000 });
  await capture('decisions');

  await page.getByRole('button', { name: 'Teams & Initiatives' }).click();
  await page.locator('.management-row').first().waitFor({ state: 'visible', timeout: 30_000 });
  await capture('teams-initiatives');

  await page.getByRole('button', { name: 'Evidence library' }).click();
  await page.locator('.source-record').first().waitFor({ state: 'visible', timeout: 30_000 });
  await capture('evidence-library');
  await page.getByRole('button', { name: 'Load public Jira demo' }).click();
  await page.getByText(/Public Apache Jira demo:/).waitFor({ state: 'visible', timeout: 30_000 });
  await page.locator('.source-record').filter({ hasText: 'KAFKA-' }).first().waitFor({ state: 'visible', timeout: 30_000 });
  await capture('jira-demo');

  await page.getByRole('button', { name: 'Notifications', exact: true }).click();
  await page.locator('.notification-panel .notification-record').first().waitFor({ state: 'visible' });
  const pendingNotification = page.locator('.notification-record').filter({ has: page.locator('.notification-actions') }).first();
  await pendingNotification.waitFor({ state: 'visible' });
  const pendingTitle = await pendingNotification.locator('.notification-content b').innerText();
  await pendingNotification.getByRole('button', { name: 'Acknowledge' }).click();
  await page.locator('.notification-record').filter({ hasText: pendingTitle }).locator('.notification-actions').waitFor({ state: 'detached' });
  await capture('notifications');

  await page.getByRole('button', { name: 'Audit log' }).click();
  await page.getByText('Workspace activity').waitFor({ state: 'visible' });
  await page.locator('.audit-record').first().waitFor({ state: 'visible' });
  await capture('audit-log');

  if (pageErrors.length) {
    throw new Error(`Browser console errors: ${pageErrors.join('; ')}`);
  }
  console.log(`Captured screenshots in ${outputDir}`);
} finally {
  await context.close();
  await browser.close();
}
