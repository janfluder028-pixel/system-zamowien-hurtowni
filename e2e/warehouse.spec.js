const { randomBytes } = require('node:crypto');

const { test, expect } = require('@playwright/test');

const accounts = {
  seller: ['demo-handel', 'DEMO_PASSWORD_SALES'],
  buyer: ['demo-zakupy', 'DEMO_PASSWORD_PURCHASING'],
  warehouse: ['demo-magazyn', 'DEMO_PASSWORD_WAREHOUSE'],
  manager: ['demo-kierownik', 'DEMO_PASSWORD_MANAGER'],
  admin: ['demo-admin', 'DEMO_PASSWORD_ADMIN'],
};

async function signIn(page, account) {
  const [username, passwordVariable] = accounts[account];
  await page.getByLabel('Nazwa użytkownika').fill(username);
  await page.getByLabel(/^Hasło:?$/).fill(process.env[passwordVariable]);
  await page.getByRole('button', { name: 'Zaloguj się' }).click();
  await expect(page.getByRole('heading', { name: 'Pulpit' })).toBeVisible();
  await expect(page.locator('.identity')).toContainText(username);
}

async function openSession(browser, baseURL, viewport = { width: 1440, height: 1000 }) {
  const context = await browser.newContext({ baseURL, viewport, locale: 'pl-PL' });
  return context.newPage();
}

async function screenshot(page, name) {
  await page.screenshot({ path: `/artifacts/screenshots/${name}.png`, fullPage: true });
}

function idFrom(page) {
  return new URL(page.url()).pathname.split('/')[2];
}

test('WEB-01 · realizacja sprzedaży 10 sztuk przy stanie 6 sztuk', async ({ browser, baseURL }) => {
  const seller = await openSession(browser, baseURL);
  const buyer = await openSession(browser, baseURL);
  const warehouse = await openSession(browser, baseURL);
  const manager = await openSession(browser, baseURL);
  let saleId;
  let saleNumber;

  await test.step('Handlowiec potwierdza zamówienie na 10 sztuk', async () => {
    const css = seller.waitForResponse(response => new URL(response.url()).pathname === '/static/warehouse.css');
    await seller.goto('/logowanie/');
    expect((await css).ok()).toBeTruthy();
    await screenshot(seller, '01-logowanie');
    await signIn(seller, 'seller');
    await seller.getByRole('link', { name: 'Sprzedaż', exact: true }).click();
    await seller.getByRole('link', { name: 'Nowe zamówienie' }).click();
    await seller.getByLabel(/^Klient:?$/).selectOption({ label: 'Pracownia Rzeczna' });
    await seller.getByLabel(/^Produkt:?$/).first().selectOption({ label: 'Pojemnik magazynowy 20 l' });
    await seller.getByLabel(/^Ilość:?$/).first().fill('10');
    await seller.getByRole('button', { name: 'Zapisz szkic' }).click();
    await expect(seller.getByRole('heading', { name: /ZS-/ })).toBeVisible();
    saleId = idFrom(seller);
    saleNumber = await seller.locator('h1').innerText();
    await seller.getByRole('button', { name: 'Potwierdź' }).click();
    await expect(seller.getByText('Oczekuje na towar', { exact: true })).toBeVisible();
    await expect(seller.getByRole('row', { name: /DEMO-001/ }).getByRole('cell').nth(2)).toHaveText('6');
    await screenshot(seller, '02-sprzedaz-oczekuje');
  });

  await test.step('Zakupy rejestrują dostawę brakujących 4 sztuk', async () => {
    await buyer.goto('/logowanie/');
    await signIn(buyer, 'buyer');
    await buyer.getByRole('link', { name: 'Braki i towar w drodze', exact: true }).click();
    const shortage = buyer.getByRole('row', { name: /DEMO-001/ }).getByRole('cell');
    await expect(shortage.nth(2)).toHaveText('4');
    await expect(shortage.nth(3)).toHaveText('0');
    await expect(shortage.nth(4)).toHaveText('4');
    await screenshot(buyer, '03-braki');
    await buyer.getByRole('checkbox', { name: 'Wybierz DEMO-001' }).check();
    await buyer.getByRole('button', { name: 'Przygotuj szkic zakupu' }).click();
    await expect(buyer.getByLabel(/^Ilość:?$/).first()).toHaveValue('4');
    await buyer.getByLabel(/^Dostawca:?$/).selectOption({ label: 'Dostawy Północ' });
    await buyer.getByRole('button', { name: 'Zapisz szkic' }).click();
    await buyer.getByRole('button', { name: 'Zarejestruj zamówienie u dostawcy' }).click();
    await expect(buyer.getByText('Zamówione', { exact: true })).toBeVisible();
  });

  await test.step('Magazyn przyjmuje 4 sztuki i wydaje 10', async () => {
    await warehouse.goto('/logowanie/');
    await signIn(warehouse, 'warehouse');
    await warehouse.getByRole('link', { name: 'Zakupy', exact: true }).click();
    await warehouse.getByRole('link', { name: /^ZZ-/ }).click();
    await warehouse.getByRole('link', { name: 'Przyjmij dostawę' }).click();
    await warehouse.getByRole('spinbutton', { name: 'Ilość przyjęta dla DEMO-001' }).fill('4');
    await screenshot(warehouse, '04-przyjecie');
    await warehouse.getByRole('button', { name: 'Zapisz przyjęcie' }).click();
    await expect(warehouse.getByRole('heading', { name: /^Przyjęcie \d+/ })).toBeVisible();
    await warehouse.getByRole('link', { name: 'Sprzedaż', exact: true }).click();
    await warehouse.getByRole('link', { name: saleNumber }).click();
    expect(idFrom(warehouse)).toBe(saleId);
    await expect(warehouse.getByText('Gotowe do wydania', { exact: true })).toBeVisible();
    warehouse.once('dialog', dialog => dialog.accept());
    await warehouse.getByRole('button', { name: 'Wydaj zamówienie' }).click();
    await expect(warehouse.getByText('Wydane', { exact: true })).toBeVisible();
    await expect(warehouse.getByRole('heading', { name: saleNumber })).toBeVisible();
    await screenshot(warehouse, '05-wydanie');
    await warehouse.getByRole('link', { name: 'Produkty', exact: true }).click();
    const inventory = warehouse.getByRole('row', { name: /DEMO-001/ }).getByRole('cell');
    for (const index of [3, 4, 5]) {
      await expect(inventory.nth(index)).toHaveText('0');
    }
    await screenshot(warehouse, '06-stany');
  });

  await test.step('Kierownik sprawdza sprzedaż, ruchy i historię', async () => {
    await manager.goto('/logowanie/');
    await signIn(manager, 'manager');
    await manager.getByRole('link', { name: 'Raporty', exact: true }).click();
    await manager.getByRole('link', { name: 'Sprzedaż według daty wydania' }).click();
    await expect(manager.getByRole('row', { name: new RegExp(saleNumber) })).toContainText('350,00');
    await screenshot(manager, '07-raport');
    await manager.getByRole('link', { name: 'Ruchy magazynowe', exact: true }).click();
    await expect(manager.getByRole('row', { name: /Wydanie.*−10/ })).toBeVisible();
    await expect(manager.getByRole('row', { name: /Przyjęcie.*\+4/ })).toBeVisible();
    await screenshot(manager, '08-ruchy');
    await manager.getByRole('navigation', { name: 'Menu główne' }).getByRole('link', { name: 'Raporty' }).click();
    await manager.getByRole('link', { name: 'Historia operacji' }).click();
    for (const label of ['Potwierdzenie sprzedaży', 'Przyjęcie dostawy', 'Wydanie']) {
      await expect(manager.getByRole('cell', { name: label, exact: true })).toBeVisible();
    }
    await screenshot(manager, '09-historia');
  });
});

test('Administracja kont i pulpit na małym ekranie', async ({ browser, baseURL }) => {
  const admin = await openSession(browser, baseURL, { width: 390, height: 844 });
  await admin.goto('/logowanie/');
  await signIn(admin, 'admin');
  await screenshot(admin, '10-pulpit-mobile');
  await admin.getByRole('link', { name: 'Konta i role' }).click();
  await admin.getByRole('link', { name: 'Nowe konto' }).click();
  await admin.getByLabel(/^Login:?$/).fill('odbior-konta');
  await admin.getByRole('checkbox', { name: 'Handlowiec' }).check();
  await admin.getByLabel(/^Hasło:?$/).fill(randomBytes(24).toString('hex'));
  await admin.getByRole('button', { name: 'Zapisz konto' }).click();
  await expect(admin.getByRole('row', { name: /odbior-konta/ })).toContainText('Handlowiec');
});
