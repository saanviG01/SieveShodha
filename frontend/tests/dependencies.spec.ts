import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("authorized dependency console", async ({ page, browser }) => {
  page.setDefaultTimeout(15000);
  const email = randomUUID() + "@example.org",
    password = randomUUID();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/login");
  const api = "/api/v1/",
    headers = { "X-Sieve": "1" };
  expect(
    (
      await page.request.post(api + "auth/register", {
        headers,
        data: { email, password, name: "University Reviewer" },
      })
    ).ok(),
  ).toBeTruthy();
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await button("Sign in").click();
  await expect(page.getByText("Total Documents")).toBeVisible();
  const upload = await page.request.post(api + "documents", {
    headers,
    multipart: {
      file: {
        name: "university.txt",
        mimeType: "text/plain",
        buffer: Buffer.from(
          "The university library opens at nine every morning.",
        ),
      },
    },
  });
  expect(upload.ok()).toBeTruthy();
  const doc = await upload.json();
  await page
    .getByRole("link", { name: "Memory Dependencies", exact: true })
    .click();
  await expect(page.getByText("Recent authorized documents")).toBeVisible();
  await page.getByLabel("Root record").selectOption("document:" + doc.id);
  await expect(page.getByText("Recorded scope including root")).toBeVisible();
  await button("Graph").click();
  await expect(page.locator(".dg-map canvas").first()).toBeVisible();
  await page.getByLabel("Graph layout").selectOption("circle");
  await button("Expand one hop").click();
  await expect(page.getByLabel("Hops")).toHaveValue("3");
  await page.locator("td").getByText("has version", { exact: true }).click();
  await expect(page.locator(".dg-info").first()).toContainText(
    "Database reference",
  );
  await page.locator(".dg-map").scrollIntoViewIfNeeded();
  await page.screenshot({ path: "../.local/dependencies7.png" });
  await page.getByLabel("Table filter").selectOption("version");
  await expect(page.locator(".dg-scroll tbody tr")).toHaveCount(1);
  await page
    .locator("td")
    .getByText(/Version 1/)
    .first()
    .click();
  await expect(page.locator(".dg-info").first()).toContainText(doc.current.id);
  const blocked = page.waitForResponse((r) =>
    r.url().includes("dependencies/export"),
  );
  await button("Export CSV").click();
  expect((await blocked).status()).toBe(404);
  const { execFileSync } = await import("node:child_process");
  execFileSync(
    process.env.TEST_PYTHON!,
    [
      "-c",
      `
from test_server import configure
configure()
from app.auth import hasher
from app.db import Session,User
import os
with Session.begin() as s:
 s.add(User(name="Reviewer",admin=True,email=os.environ["TEST_EMAIL"],password=hasher.hash(os.environ["TEST_PASS"])))
`,
    ],
    {
      cwd: "../backend",
      env: { ...process.env, TEST_EMAIL: "admin" + email, TEST_PASS: password },
    },
  );
  const admin = await browser.newPage();
  const host = "http://localhost:5174" + api;
  expect(
    (
      await admin.request.post(host + "auth/login", {
        headers,
        data: { email: "admin" + email, password },
      })
    ).ok(),
  ).toBeTruthy();
  await expect
    .poll(
      async () =>
        (await (await page.request.get(api + "documents/" + doc.id)).json())
          .current.processing,
      { timeout: 45000 },
    )
    .toBe("Completed");
  expect(
    (
      await admin.request.post(host + "documents/" + doc.id + "/review", {
        headers,
        data: { status: "Approved" },
      })
    ).ok(),
  ).toBeTruthy();
  await admin.close();
  const download = page.waitForEvent("download");
  await button("Export CSV").click();
  expect((await download).suggestedFilename()).toBe("dependencies.csv");
  await page.goto("/documents/" + doc.id);
  await page.getByRole("link", { name: "Trace version lineage" }).click();
  await expect(page.getByLabel("Direction")).toHaveValue("reverse");
  await page.goto("/memory-dependencies/graph?root=document:" + doc.id);
  await button("Path finder").click();
  await page.getByLabel("Destination type").selectOption("version");
  await page
    .getByLabel("Destination record")
    .selectOption("version:" + doc.current.id);
  await expect(page.getByText(/Shortest found/)).toBeVisible();
  await button("Impact analysis").click();
  await page.getByLabel("Simulate").selectOption("unavailable");
  await expect(page.getByText(/Hypothetical outcome/)).toBeVisible();
  await button("Consistency").click();
  await expect(page.getByText("Provenance review")).toBeVisible();
  await button("Timeline").click();
  await expect(page.getByText(/document created/)).toBeVisible();
  await button("Lineage").click();
  await expect(page.getByLabel("Direction")).toHaveValue("reverse");
  await page.getByLabel("Direction").selectOption("forward");
  await expect(
    page.locator("td").getByText("has version", { exact: true }),
  ).toBeVisible();
  await button("Toggle theme").click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator(".dg-map canvas").first()).toBeVisible();
  await page.screenshot({
    path: "../.local/dependencies7-mobile.png",
    fullPage: true,
  });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  expect(errors).toEqual([]);
});
