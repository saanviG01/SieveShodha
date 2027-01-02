import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("protected workspace and document lifecycle", async ({ page }) => {
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.status() >= 400 && r.status() !== 401)
      console.log(r.status(), r.url());
  });
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const field = (name: string) => page.getByLabel(name, { exact: true });
  const link = (name: string) =>
    page.getByRole("link", { name, exact: true }).first();
  const snap = async (name: string) => {
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(350);
    await page.screenshot({ path: "../.local/" + name + ".png" });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  };
  await page.goto("/documents");
  await expect(page).toHaveURL(/login/);
  await snap("login");
  await button("Sign in").click();
  await expect(page.getByText("Enter a valid email address.")).toBeVisible();
  await link("Create account").click();
  await field("Full name").fill("Avery Shah");
  await field("Email address").fill(email);
  await field("Password").fill(password);
  await field("Confirm password").fill(password);
  await button("Create account").click();
  await expect(page).toHaveURL(/login/);
  await expect(page.getByRole("heading", { name: "Welcome back", exact: true })).toBeVisible();
  await field("Email address").fill(email);
  await field("Password").fill(password);
  await button("Sign in").click();
  await expect(page.getByText("Total Documents")).toBeVisible();
  await snap("empty");
  await link("Knowledge Sources").click();
  await button("Create source").click();
  await field("Source name").fill("Research archive");
  await button("Save source").click();
  await expect(page.getByText("Research archive")).toBeVisible();
  await link("Upload Document").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "analysis.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Testing"),
  });
  await field("Source name").selectOption({ label: "Research archive" });
  await button("Upload documents").click();
  await expect(page.getByText("7 B Uploaded")).toBeVisible({ timeout: 45000 });
  await link("View Documents").click();
  await button("Grid view").click();
  await link("analysis.txt").click();
  await expect(page.getByText("Scan status", { exact: true })).toBeVisible();
  const dl = page.waitForEvent("download");
  await button("Download").click();
  expect((await dl).suggestedFilename()).toBe("analysis.txt");
  await button("Edit metadata").click();
  await field("Document title").fill("Notes");
  await button("Save changes").click();
  await expect(page.getByRole("heading", { name: "Notes" })).toBeVisible();
  await link("Dashboard").click();
  await expect(page.getByText("Total Documents")).toBeVisible();
  await page.waitForTimeout(900);
  await snap("dashboard");
  for (const width of [820, 390]) {
    await page.setViewportSize({ width, height: 850 });
    await snap("dashboard" + width);
    await button("Toggle sidebar").click();
    await link("Documents").click();
    await expect(link("Notes")).toBeVisible();
    await snap("documents" + width);
    await button("Toggle sidebar").click();
    await link("Dashboard").click();
    await expect(page.getByText("Total Documents")).toBeVisible();
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const item of [
    "Drift Monitor",
    "Investigations",
    "Quarantine",
    "Recovery Center",
    "Security Reports",
  ]) {
    await link(item).click();
    await expect(
      page.getByRole("heading", { name: item, exact: true }),
    ).toBeVisible();
    await expect(page.getByText("Coming Soon")).toBeVisible();
  }
  await page.goto("/user-management");
  await expect(
    page.getByText("This page requires administrator privileges."),
  ).toBeVisible();
  await link("Documents").click();
  await button("Delete document").click();
  await button("Confirm").click();
  await expect(page.getByText(/No documents found/)).toBeVisible();
  await link("Audit Logs").click();
  await expect(
    page.getByRole("cell", { name: "Document deleted" }),
  ).toBeVisible();
  await button("Toggle theme").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await button("Logout").click();
  await expect(page).toHaveURL(/login/);
  expect(errors).toEqual([]);
});

test("administrator review and account management", async ({ page }) => {
  const { execFileSync } = await import("node:child_process");
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  const fixture = `
from test_server import configure
configure()
from app.auth import hasher
from app.db import User,Session
import os
with Session() as s:
 s.add(User(name='Test Administrator',admin=True,email=os.environ['E2E_EMAIL'],password=hasher.hash(os.environ['E2E_PASS'])))
 s.add(User(name='Review Target',email='target-'+os.environ['E2E_EMAIL'],password=hasher.hash(os.environ['E2E_PASS'])))
 s.commit()
`;
  execFileSync(
    process.env.TEST_PYTHON || ".runtime/Scripts/python.exe",
    ["-c", fixture],
    {
      cwd: "../backend",
      env: { ...process.env, E2E_EMAIL: email, E2E_PASS: password },
    },
  );
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const link = (name: string) =>
    page.getByRole("link", { name, exact: true }).first();
  await page.goto("/login");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await button("Sign in").click();
  await expect(page.getByText("Registered Users")).toBeVisible();
  await link("Upload Document").click();
  await page.locator("input[type=file]").setInputFiles({
    name: "review.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Review"),
  });
  await button("Upload documents").click();
  await expect(page.getByText("6 B Uploaded")).toBeVisible({ timeout: 45000 });
  await link("View Documents").click();
  await link("review.txt").click();
  await page.getByLabel("Review decision").selectOption("Approved");
  await page.getByLabel("Comments").fill("Reviewed for publication");
  await button("Record review").click();
  await expect(
    page.getByText("Approved", { exact: true }).first(),
  ).toBeVisible();
  await expect(page.getByText("Scan status", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Reviewed for publication")).toBeVisible();
  await link("User Management").click();
  await page.getByLabel("Search users").fill("target-" + email);
  await button("Review Target").first().click();
  await button("Deactivate account").click();
  await button("Confirm").click();
  await expect(
    page.getByText("Inactive", { exact: true }).first(),
  ).toBeVisible();
  await link("Settings").click();
  await button("Save application settings").click();
  await expect(page.getByText("Changes saved").first()).toBeVisible();
  await link("Audit Logs").click();
  const csv = page.waitForEvent("download");
  await link("Export CSV").click();
  expect((await csv).suggestedFilename()).toBe("activity.csv");
  await button("Logout").click();
});
