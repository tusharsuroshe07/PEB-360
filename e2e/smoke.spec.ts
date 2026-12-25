import { expect, test } from '@playwright/test';

const TEST_EMAIL = 'ci.e2e@peb360.local';
const TEST_PASS = 'CiTestPass123!';
const INITIAL_NAME = 'CI Tester';
const RENAMED_NAME = 'CI Engineer';
const NEW_PROJECT_NAME = 'E2E Storage 20x35m';

test('auth, account, new project, review, view reset, and logout smoke flow', async ({ page }) => {
  const consoleErrors: string[] = [];
  const unexpectedFailures: string[] = [];

  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      const txt = msg.text();
      // Ignore expected 401 console notices from unauthenticated session check / wrong password test
      if (!txt.includes('401') && !txt.includes('status of 401')) {
        consoleErrors.push(txt);
      }
    }
  });
  page.on('response', (res) => {
    const status = res.status();
    const url = res.url();
    if (status >= 400) {
      const isExpected401 =
        status === 401 && (url.endsWith('/api/v1/auth/me') || url.endsWith('/api/v1/auth/login'));
      if (!isExpected401) {
        unexpectedFailures.push(`${status} ${url}`);
      }
    }
  });

  // 1. Initial Sign In screen
  await page.goto('/');
  await expect(page.getByText('PEB 360')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign In to Workbench' })).toBeVisible();

  // 2. Register — must NOT auto-login; redirects to Sign In with success notice
  await page.getByRole('button', { name: 'Create Account' }).first().click();
  await page.locator('#auth-fullname').fill(INITIAL_NAME);
  await page.locator('#auth-email').fill(TEST_EMAIL);
  await page.locator('#auth-password').fill(TEST_PASS);
  await page.locator('form').getByRole('button', { name: 'Create Account' }).click();

  await expect(page.getByRole('status')).toContainText('Account created successfully');
  await expect(page.getByRole('button', { name: 'Sign In to Workbench' })).toBeVisible();

  // 3. Invalid password rejected with generic error
  await page.locator('#auth-password').fill('WrongPass999!');
  await page.getByRole('button', { name: 'Sign In to Workbench' }).click();
  await expect(page.getByRole('alert')).toContainText('Invalid email or password.');

  // 4. Valid login opens 3D workbench and finishes initial preset load + analysis
  await page.locator('#auth-password').fill(TEST_PASS);
  await page.getByRole('button', { name: 'Sign In to Workbench' }).click();
  await expect(page.getByRole('button', { name: new RegExp(INITIAL_NAME) })).toBeVisible();
  await expect(page.locator('canvas').first()).toBeVisible();
  await expect(page.locator('button[title="Create New Project"]')).toBeEnabled({ timeout: 20000 });
  await expect(page.getByRole('button', { name: 'Analyze' })).toBeEnabled({ timeout: 20000 });

  // 5. Update Account Profile display name
  await page.locator(`button[title="Account settings (${TEST_EMAIL})"]`).click();
  await expect(page.getByRole('heading', { name: 'Account Settings' })).toBeVisible();
  const nameInput = page.locator('form input[type="text"]').first();
  await nameInput.fill(RENAMED_NAME);
  await page.getByRole('button', { name: 'Save Profile' }).click();
  await expect(page.getByText('Profile updated successfully.')).toBeVisible();
  await page.getByRole('button', { name: 'Close account modal' }).click();
  await expect(page.getByRole('button', { name: new RegExp(RENAMED_NAME) })).toBeVisible();

  // 6. Create New Project with EC3 & verify EC3 National Annex selector appears
  await page.locator('button[title="Create New Project"]').click();
  await expect(page.getByRole('heading', { name: 'Create New Project' })).toBeVisible();
  await page.getByPlaceholder('e.g. Pune Cold Storage 20x40m').fill(NEW_PROJECT_NAME);
  const selects = page.locator('aside form select');
  await selects.nth(2).selectOption('EC3'); // Primary Design Code
  await page.getByRole('button', { name: 'Create & Open Project' }).click();

  await expect(page.getByText('EC3 National Annex')).toBeVisible();
  await expect(page.getByText(NEW_PROJECT_NAME).first()).toBeVisible();

  // 7. Verify project in My Projects drawer & approve review log
  await page.locator('button[title="Open My Saved Projects & Review History"]').click();
  await expect(page.getByRole('heading', { name: 'My Projects' })).toBeVisible();
  await expect(page.locator('aside').getByText('ACTIVE', { exact: true }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Review' }).first().click();
  await page.getByPlaceholder('Add review note (optional)...').fill('E2E Approved');
  await page.getByRole('button', { name: 'Approve' }).click();
  await expect(page.locator('aside').getByText('APPROVED', { exact: true }).first()).toBeVisible();
  await expect(page.locator('aside').getByText('E2E Approved')).toBeVisible();

  // Close drawer via reload and verify session persists
  await page.reload();
  await expect(page.getByRole('button', { name: new RegExp(RENAMED_NAME) })).toBeVisible();

  // 8. Logout returns to Sign In screen
  await page.locator(`button[title="Sign out (${TEST_EMAIL})"]`).click();
  await expect(page.getByRole('button', { name: 'Sign In to Workbench' })).toBeVisible();

  expect(consoleErrors, `Unexpected console errors: ${consoleErrors.join('; ')}`).toEqual([]);
  expect(unexpectedFailures, `Unexpected HTTP >= 400: ${unexpectedFailures.join('; ')}`).toEqual([]);
});
