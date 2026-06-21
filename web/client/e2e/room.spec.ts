import { expect, test, type Browser, type Page } from '@playwright/test';

const clientUrl = '/';
const serverBase = 'http://127.0.0.1:8000';

test('creates a room from the browser UI', async ({ page }) => {
  const roomCode = await createRoom(page, 'Host');

  await expect(page.getByTestId('connection-status')).toContainText('Connected');
  await expect(page.getByTestId('room-chip')).toContainText(roomCode);
  await expect(page.getByTestId('seat')).toHaveCount(1);
  await expect(page.getByTestId('seat').first()).toContainText('Host');
});

test('creates a room and joins three more browser clients', async ({ browser }) => {
  const host = await newPlayerPage(browser);
  const roomCode = await createRoom(host, 'Host');
  const guests = await Promise.all(
    ['Player 2', 'Player 3', 'Player 4'].map(async (name) => {
      const guest = await newPlayerPage(browser);
      await joinRoom(guest, roomCode, name);
      return guest;
    }),
  );

  await expect(host.getByTestId('seat')).toHaveCount(4);
  for (const name of ['Host', 'Player 2', 'Player 3', 'Player 4']) {
    await expect(host.getByTestId('seat-list')).toContainText(name);
  }

  for (const page of [host, ...guests]) {
    await page.context().close();
  }
});

test('host can start the next round after four players join', async ({ browser }) => {
  const host = await newPlayerPage(browser);
  const roomCode = await createRoom(host, 'Host');
  const guests = [];
  for (const name of ['Player 2', 'Player 3', 'Player 4']) {
    const guest = await newPlayerPage(browser);
    await joinRoom(guest, roomCode, name);
    guests.push(guest);
  }

  await expect(host.getByTestId('seat')).toHaveCount(4);
  await expect(host.getByTestId('start-round-button')).toBeEnabled();
  await host.getByTestId('start-round-button').click();
  await expect(host.getByTestId('phase-label')).toContainText('Pre_round');

  for (const page of [host, ...guests]) {
    await page.context().close();
  }
});

async function newPlayerPage(browser: Browser): Promise<Page> {
  const context = await browser.newContext();
  return context.newPage();
}

async function createRoom(page: Page, displayName: string): Promise<string> {
  await page.goto(clientUrl);
  await page.getByTestId('server-base-input').fill(serverBase);
  await page.getByTestId('create-display-name-input').fill(displayName);
  await page.getByTestId('create-room-button').click();
  await expect(page.getByTestId('room-chip')).toBeVisible();

  const chipText = (await page.getByTestId('room-chip').textContent()) ?? '';
  const match = chipText.match(/[A-Z2-9]{5}/);
  expect(match, `Room chip should contain a room code, got: ${chipText}`).not.toBeNull();
  return match?.[0] ?? '';
}

async function joinRoom(page: Page, roomCode: string, displayName: string): Promise<void> {
  await page.goto(clientUrl);
  await page.getByTestId('server-base-input').fill(serverBase);
  await page.getByTestId('join-room-code-input').fill(roomCode);
  await page.getByTestId('join-display-name-input').fill(displayName);
  await page.getByTestId('join-room-button').click();
  await expect(page.getByTestId('room-chip')).toContainText(roomCode);
  await expect(page.getByTestId('connection-status')).toContainText('Connected');
}
