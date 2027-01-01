import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { randomUUID } from "node:crypto";
test("review, publish, explore and retrieve private knowledge", async ({
  page,
  browser,
}) => {
  test.setTimeout(240000);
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
    await page.screenshot({ path: "../.local/memory-" + name + ".png" });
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
      "The university library opens at nine on weekdays. Students may borrow up to six books for two weeks. ".repeat(
        32,
      ),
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
  await admin.close();
  await expect(button("Generate memory")).toBeEnabled();
  await button("Generate memory").click();
  await link("Embedding Jobs").click();
  await expect(
    page.getByText("Completed", { exact: true }).first(),
  ).toBeVisible({ timeout: 60000 });
  await link("Memory Library").click();
  await expect(page.locator(".memTile").first()).toBeVisible();
  await snap("library", 1440);
  await button("Table view").click();
  await expect(
    page.getByRole("columnheader", { name: "Retrievals" }),
  ).toBeVisible();
  await button("Card view").click();
  const firstPassage = link("Library handbook.txt · 1.1");
  const firstMemory = await firstPassage.getAttribute("href");
  await firstPassage.click();
  await page.getByText("Source and provenance").click();
  await expect(page.getByText("memory hash")).toBeVisible();
  await snap("detail", 1440);
  await link("Explore").click();
  await expect(page.getByText("Connections", { exact: true })).toBeVisible();
  await button("Zoom in").click();
  await button("Fit graph").click();
  await button("Show labels").click();
  await snap("graph", 1440);
  await page.getByLabel("Relationship filter").selectOption("Chunk");
  await page
    .getByRole("button", { name: /Chunk 1/ })
    .first()
    .click();
  await page.getByLabel("Relationship filter").selectOption("Similar");
  await page
    .getByRole("button", { name: /Similar .*Cosine similarity/ })
    .first()
    .click();
  await expect(page.getByText("Review passages")).toBeVisible();
  await button("Confirm relationship").click();
  await expect(page.getByText("Relationship confirmed")).toBeVisible();
  await page
    .getByLabel("Relationship filter")
    .selectOption("Confirmed relationship");
  await page
    .getByRole("button", { name: /Confirmed relationship .*Cosine/ })
    .first()
    .click();
  await button("Dismiss suggestion").click();
  await expect(page.getByText("Relationship dismissed")).toBeVisible();
  await link("Semantic Search").click();
  await page
    .getByLabel("Document", { exact: true })
    .selectOption({ label: "Library handbook.txt" });
  await page.getByLabel("Search approved knowledge").fill("library");
  for (const mode of ["semantic", "keyword", "hybrid"]) {
    await page.getByLabel("Mode", { exact: true }).selectOption(mode);
    await button("Search").click();
    await expect(
      page
        .getByText(
          mode === "hybrid"
            ? /RRF score/
            : mode === "keyword"
              ? /Keyword rank/
              : /Cosine similarity/,
        )
        .first(),
    ).toBeVisible({ timeout: 100000 });
  }
  await snap("search", 1440);
  await button("Toggle theme").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await expect(page.getByText("Theme updated")).toHaveCount(0);
  await snap("tablet", 820);
  await snap("mobile", 390);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(firstMemory!);
  await button("Deactivate").click();
  await button("Activate").click();
  await button("Re-embed").click();
  await expect(page.getByText("Job queued")).toBeVisible();
  await link("Memory Timeline").click();
  await expect(page.getByText("Created and activated").first()).toBeVisible();
  await link("Retrieval Logs").click();
  await page.getByLabel("Mode", { exact: true }).selectOption("hybrid");
  await button("Apply filters").click();
  await expect(page.getByText(/semantic ·/)).toHaveCount(0);
  await button("Ranked results").first().click();
  await expect(page.getByText(/RRF score/).first()).toBeVisible();
  await link("Memory Library").click();
  await link("Details").click();
  page.once("dialog", (d) => d.accept());
  await button("Archive").click();
  await expect(page.locator(".memTile .badge.Archived")).toBeVisible();
});
