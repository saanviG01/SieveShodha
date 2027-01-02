import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("processing, provenance, comparison and restoration", async ({ page }) => {
  test.setTimeout(180000);
  const addr = randomUUID() + "@example.org",
    password = randomUUID();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const link = (name: string) =>
    page.getByRole("link", { name, exact: true }).first();
  const file = (value: string) => ({
    name: "guide.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(value),
  });
  const snap = async (name: string, width: number) => {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(450);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: "../.local/phase2-" + name + ".png" });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  };
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Morgan Patel");
  await page.getByLabel("Email address").fill(addr);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await button("Create account").click();
  await expect(page).toHaveURL(/login/);
  await expect(page.getByRole("heading", { name: "Welcome back", exact: true })).toBeVisible();
  await page.getByLabel("Email address").fill(addr);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await button("Sign in").click();
  await link("Knowledge Sources").click();
  await button("Create source").click();
  await page.getByLabel("Source name").fill("Library");
  await button("Save source").click();
  await expect(page.getByText("Library", { exact: true })).toBeVisible();
  await link("Upload Document").click();
  await page
    .locator("input[type=file]")
    .setInputFiles([
      file("Reference sheet\n\nNotes and questions."),
      { ...file("Additional notes"), name: "notes.txt" },
    ]);
  await page.getByLabel("Source name").selectOption({ label: "Library" });
  await button("Upload documents").click();
  await expect(page.getByText(/B Uploaded/)).toHaveCount(2);
  await link("Processing Queue").click();
  await expect(link("guide.txt · v1")).toBeVisible();
  await expect(page.locator("tbody .Completed")).toHaveCount(2, {
    timeout: 90000,
  });
  await snap("queue", 1440);
  await link("guide.txt · v1").click();
  await button("Extracted Content").click();
  await page.getByLabel("Search text").fill("questions");
  await expect(page.locator("mark")).toHaveText("questions");
  await snap("reader", 820);
  await button("Document Chunks").click();
  await page.getByLabel("Search chunks").fill("Notes");
  await expect(page.getByText(/Chunk 1/).first()).toBeVisible();
  await snap("chunks", 390);
  await page.setViewportSize({ width: 1440, height: 900 });
  await button("Metadata").click();
  await expect(page.getByText("UTF-8-sig", { exact: false })).toBeVisible();
  await button("Provenance").click();
  await page.locator(".flow button").last().click();
  await expect(link("Explore chunks")).toBeVisible();
  await snap("provenance", 1440);
  await button("Integrity").click();
  await button("Verify File Integrity").click();
  await expect(page.getByText("Integrity check recorded")).toBeVisible();
  await button("Overview").click();
  await button("Upload new version").click();
  await page
    .locator("input[type=file]")
    .setInputFiles(file("Reference sheet\n\nRevised notes."));
  await button("Upload revision").click();
  await expect(page.getByText("Version queued")).toBeVisible();
  await button("Version History").click();
  await expect(page.locator("article .Completed")).toHaveCount(2, {
    timeout: 35000,
  });
  await link("Compare").click();
  await expect(page.getByText(/Revised notes/)).toBeVisible();
  await button("Unified view").click();
  await snap("comparison", 1440);
  await link("Version history").click();
  await button("Restore").click();
  await button("Confirm").click();
  await expect(page.getByText(/Restored from v1/)).toBeVisible();
  await link("Integrity Monitor").click();
  await expect(page.locator("article")).toHaveCount(4);
  await button("Toggle theme").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await snap("integrity", 390);
});

test("administrator can hold, cancel and retry a job", async ({ page }) => {
  test.setTimeout(120000);
  const { execFileSync } = await import("node:child_process");
  const email = randomUUID() + "@example.org",
    password = randomUUID(),
    filename = randomUUID() + ".txt";
  execFileSync(
    process.env.TEST_PYTHON || ".runtime/Scripts/python.exe",
    [
      "-c",
      `
from test_server import configure
configure()
from app.auth import hasher
from app.db import User,Session
import os
with Session.begin() as s:
 s.add(User(name="Processing Admin",admin=True,email=os.environ["E2E_EMAIL"],password=hasher.hash(os.environ["E2E_PASS"])))
`,
    ],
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
  await link("Settings").click();
  const original = await (
    await page.request.get("/api/v1/settings/processing")
  ).json();
  try {
    await page.getByLabel("Automatically process uploads").uncheck();
    await button("Save processing settings").click();
    await expect(page.getByText("Changes saved").first()).toBeVisible();
    await link("Upload Document").click();
    await page
      .locator("input[type=file]")
      .setInputFiles({
        name: "invalid.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(""),
      });
    await expect(page.getByText(/check file type/)).toBeVisible();
    await page
      .locator("input[type=file]")
      .setInputFiles({
        name: filename,
        mimeType: "text/plain",
        buffer: Buffer.from("A draft for review."),
      });
    await button("Upload documents").click();
    await expect(page.getByText(/B Uploaded/)).toBeVisible();
    await link("Processing Queue").click();
    await page.getByLabel("Search records").fill(filename);
    const row = page.locator("tbody tr").filter({ hasText: filename }).first();
    await row.getByText("Cancel", { exact: true }).click();
    await button("Confirm").click();
    await row.getByText("Retry", { exact: true }).click();
    await expect(row.locator(".Completed")).toBeVisible({ timeout: 50000 });
    await page.reload();
    await button("Notifications").click();
    await link("Job").click();
    await expect(page.getByText("Job details")).toBeVisible();
  } finally {
    await page.request.put("/api/v1/settings/processing", {
      data: original,
      headers: { "X-Sieve": "1" },
    });
  }
});
