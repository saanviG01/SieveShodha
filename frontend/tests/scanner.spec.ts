import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("Scanner automatic and manual inspection, privacy and review", async ({
  page,
}) => {
  test.setTimeout(390000);
  const email = randomUUID() + "@example.org",
    pass = randomUUID();
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  const link = (name: string) =>
    page.getByRole("link", { name, exact: true }).first();
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Scanner reviewer");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(pass);
  await page.getByLabel("Confirm password").fill(pass);
  await btn("Create account").click();
  await expect(page).toHaveURL(/login/);
  await expect(page.getByRole("heading", { name: "Welcome back", exact: true })).toBeVisible();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(pass);
  await btn("Sign in").click();
  await link("Security Scanner").click();
  await expect(page.getByText("Documents inspected")).toBeVisible();
  await expect(page.getByText("No matching findings")).toBeVisible();
  await expect(page.locator(".scanner nav").getByText("settings")).toHaveCount(
    0,
  );
  await link("Upload Document").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "Synthetic.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Synthetic contact sample@example.invalid"),
  });
  await btn("Upload documents").click();
  await expect(page.getByText(/B Uploaded/)).toBeVisible();
  await link("Security Scanner").click();
  await expect(link("Email address")).toBeVisible({ timeout: 270000 });
  await page.screenshot({
    path: "../.local/scanner-overview.png",
    fullPage: true,
  });
  await btn("Toggle theme").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.screenshot({ path: "../.local/scanner-dark.png", fullPage: true });
  await link("Email address").click();
  await expect(page.getByText(/Value withheld/)).toBeVisible();
  await expect(page.getByText(/sample@example/)).toHaveCount(0);
  await btn("Request review").click();
  await expect(page.getByText("Review · Under Review")).toBeVisible();
  await page.locator(".scanner nav").getByText("findings").click();
  await page.getByLabel("severity", { exact: true }).selectOption("Medium");
  await expect(link("Email address")).toBeVisible();
  await btn("New scan").click();
  await page.getByRole("radio").first().check();
  await page.getByLabel("Scan type").selectOption("Quick");
  await btn("Start scan").click();
  await expect(page.getByText(/Original assessment/)).toBeVisible({
    timeout: 90000,
  });
  await page.setViewportSize({ width: 390, height: 850 });
  await expect(link("Email address")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(500);
  await page.screenshot({
    path: "../.local/scanner-mobile.png",
    fullPage: false,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await link("Document security").click();
  await expect(link("Scan history")).toBeVisible();
});
test("Administrator checks enforcement preview and rule revisions", async ({
  page,
}) => {
  test.setTimeout(150000);
  const { execFileSync } = await import("node:child_process");
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  execFileSync(
    process.env.TEST_PYTHON || ".runtime/Scripts/python.exe",
    [
      "-c",
      `
from test_server import configure
configure()
import os
from app.db import User, Session
from app.auth import hasher
with Session.begin() as s:
 s.add(User(name="Scanner Admin",admin=True,email=os.environ["TEST_EMAIL"],password=hasher.hash(os.environ["TEST_PASS"])))
`,
    ],
    {
      cwd: "../backend",
      env: { ...process.env, TEST_EMAIL: email, TEST_PASS: password },
    },
  );
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page
    .getByRole("link", { name: "Security Scanner", exact: true })
    .click();
  const nav = page.locator(".scanner nav");
  await nav.getByText("settings", { exact: true }).click();
  await expect(page.getByText(/Enforcing the saved requirements/)).toBeVisible({
    timeout: 60000,
  });
  page.on("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Changes saved").first()).toBeVisible();
  await nav.getByText("rules", { exact: true }).click();
  const card = page
    .locator(".scanner section")
    .filter({ has: page.getByRole("heading", { name: /hidden/i }) })
    .first();
  const heading = card.locator("h2"),
    old = Number((await heading.innerText()).match(/v(\d+)/i)![1]);
  await card.getByRole("button", { name: "Save rule", exact: true }).click();
  await expect(heading).toContainText("v" + (old + 1));
  await card.getByRole("button", { name: "Rule history" }).click();
  await expect(card.getByText(/records?/).first()).toBeVisible();
});
