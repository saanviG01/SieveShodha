import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
test("ask and inspect a local grounded response", async ({ page, browser }) => {
  test.setTimeout(420000);
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => console.log(e.message));
  const pass = randomUUID(),
    email = randomUUID() + "@example.org";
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
 for prefix in ["","admin"]:
  s.add(User(name="Library team",email=prefix+os.environ["TEST_EMAIL"],admin=bool(prefix),password=hasher.hash(os.environ["TEST_PASS"])))
`,
    ],
    {
      cwd: "../backend",
      env: { ...process.env, TEST_EMAIL: email, TEST_PASS: pass },
    },
  );
  const admin = await browser.newPage();
  async function login(p, prefix = "") {
    await p.goto("http://localhost:5174/login");
    await p.getByLabel("Email address").fill(prefix + email);
    await p.getByLabel("Password", { exact: true }).fill(pass);
    await p.getByRole("button", { name: "Sign in" }).click();
    await expect(p.getByText("Total Documents")).toBeVisible({
      timeout: 30000,
    });
  }
  const button = (name) => page.getByRole("button", { name, exact: true });
  const link = (name) => page.getByRole("link", { name, exact: true }).first();
  const snap = async (name, width) => {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(600);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: "../.local/ai-" + name + ".png" });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
  };
  await login(page);
  await page.goto("/memory-library");
  await expect(page.getByText(/No memories here/)).toBeVisible();
  await page.goto("/embedding-models");
  await expect(
    page.getByRole("heading", { name: "Unauthorized access" }),
  ).toBeVisible();
  await page.goto("/upload-document");
  await page.locator("input[type=file]").setInputFiles({
    name: "Library handbook.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "Undergraduate students may borrow five books. Books must be returned within fourteen days.",
    ),
  });
  await button("Upload documents").click();
  await link("View Documents").click();
  await link("Library handbook.txt").click();
  await expect(button("Generate memory")).toBeDisabled();
  await expect(
    page.getByText("Completed", { exact: true }).first(),
  ).toBeVisible({ timeout: 60000 });
  await login(admin, "admin");
  await admin.goto(page.url());
  await admin.getByLabel("Review decision").selectOption("Approved");
  await admin.getByRole("button", { name: "Record review" }).click();
  await expect(admin.getByText("Eligible", { exact: true })).toBeVisible();
  await admin.goto("http://localhost:5174/embedding-models");
  await expect(admin.getByText("AI Memory Settings")).toBeVisible();
  await admin.goto("/language-models");
  await expect(admin.getByText("Ollama health")).toBeVisible();
  await admin.screenshot({ path: "../.local/ai-models.png" });
  await admin.close();
  await expect(button("Generate memory")).toBeEnabled();
  await button("Generate memory").click();
  await link("Embedding Jobs").click();
  await expect(
    page.getByText("Completed", { exact: true }).first(),
  ).toBeVisible({ timeout: 60000 });
  await link("Memory Library").click();
  await expect(page.locator(".memTile").first()).toBeVisible();

  await page.goto("/ai-workspace");
  await expect(page.getByText("Ask your knowledge.")).toBeVisible();
  await snap("workspace", 1440);
  await snap("tablet", 820);
  await snap("mobile", 390);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/documents");
  await link("Chat with Document").click();
  await expect(page.locator(".aiScope")).toContainText("Library handbook");
  await page
    .getByLabel("Ask a question")
    .fill("How many books can undergraduate students borrow?");
  await button("Send").click({ timeout: 30000 });
  await expect(page.locator(".aiTurn")).toBeVisible({ timeout: 180000 });
  await snap("answer", 1440);
  await expect(page.locator(".aiRef").first()).toBeVisible();
  await page.locator(".aiRef").first().click();
  await expect(page.locator(".aiEvidence").first()).toBeVisible();
  await snap("citation", 1440);
  await page.keyboard.press("Escape");
  await button("Inspect response").click();
  await expect(page.getByText("Response Inspector")).toBeVisible();
  await snap("inspector", 1440);
  await button("Relationships").click();
  await snap("graph", 1440);
  await page.keyboard.press("Escape");
  await button("Helpful").click();
  await expect(button("Helpful")).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(page.locator(".aiRef").first()).toBeVisible();
  await snap("answer-mobile", 390);
  await page.setViewportSize({ width: 1440, height: 900 });
  await button("Regenerate").click();
  await button("Stop generation").click();
  await expect(
    page.getByText("Cancelled", { exact: true }).first(),
  ).toBeVisible({ timeout: 30000 });
  await button("Conversation settings").click();
  await page.getByLabel("Title", { exact: true }).fill("Library questions");
  await button("Rename").click();
  await expect(page.locator(".aiTop h2")).toHaveText("Library questions");
  for (const route of [
    "response-history",
    "ai-usage",
    "conversations",
    "ai-preferences",
  ]) {
    await page.goto("/" + route);
    await expect(page.locator("main h1")).toBeVisible();
    await snap(route, 1440);
  }
});
