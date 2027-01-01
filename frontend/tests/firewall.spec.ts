import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";
test("Firewall administration", async ({ page }) => {
  test.setTimeout(150000);
  page.setDefaultTimeout(15000);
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
 s.add(User(name="Firewall Admin",admin=True,email=os.environ["TEST_EMAIL"],password=hasher.hash(os.environ["TEST_PASS"])))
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

  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const tab = (name: string) =>
    page.locator(".fw nav").getByText(name, { exact: true }).click();
  page.on("dialog", (d) => d.accept("Synthetic verification"));
  await page
    .getByRole("link", { name: "Memory Firewall", exact: true })
    .click();
  await expect(page.getByText("Monitor mode")).toBeVisible({ timeout: 30000 });
  await page.waitForTimeout(650);
  await page.screenshot({ path: "../.local/firewall-desktop.png" });
  await button("Toggle theme").click();
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.screenshot({ path: "../.local/firewall-mobile.png" });
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await page.setViewportSize({ width: 1440, height: 900 });
  await tab("Policies");
  await button("Create policy").click();
  const code = "browser" + randomUUID().slice(0, 8);
  await page.getByLabel("Policy code").fill(code);
  await page.getByLabel("Policy name").fill(code);
  const subject = page.getByRole("combobox", { name: "User", exact: true });
  const option = subject
    .getByRole("option", { name: /Firewall Admin/ })
    .first();
  await subject.selectOption((await option.getAttribute("value")) as string);
  await page.getByLabel("MEMORY_SEARCH").check();
  await button("Validate and preview").click();
  await button("Save draft").click();
  const row = page.locator("tbody tr").filter({ hasText: code }).first();
  await expect(row).toBeVisible({ timeout: 30000 });
  await row.getByText("Publish", { exact: true }).click();
  await expect(row.getByText("Active", { exact: true })).toBeVisible({
    timeout: 30000,
  });
  await row.getByText("Version history").click();
  await row.getByText("Disable", { exact: true }).click();
  await expect(row.getByText("Disabled", { exact: true })).toBeVisible({
    timeout: 30000,
  });
  await tab("Purposes");
  await expect(
    page.getByText("General Assistance", { exact: true }).first(),
  ).toBeVisible();
  await tab("Classifications");
  await expect(
    page.getByText("Classify selected", { exact: false }),
  ).toBeVisible();
  await tab("Decisions");
  await page.getByLabel("Search decisions").fill("MEMORY_SEARCH");
  await tab("Requests");
  await expect(button("Submit request")).toBeVisible();
  await tab("Simulator");
  await expect(button("Simulate")).toBeVisible();
  await tab("Settings");
  await expect(page.getByText("Enforcement readiness")).toBeVisible({
    timeout: 60000,
  });
  await expect(button("Activate restriction")).toBeVisible();
});

test("Purpose, classification, grant and emergency lifecycle", async ({
  page,
  browser,
  baseURL,
}) => {
  test.setTimeout(240000);
  expect(baseURL).toBe("http://localhost:5174");
  page.setDefaultTimeout(30000);
  const who = "fw" + randomUUID().slice(0, 8);
  const password = randomUUID();
  const { execFileSync } = await import("node:child_process");
  execFileSync(
    process.env.TEST_PYTHON || ".runtime/Scripts/python.exe",
    [
      "-c",
      `
from test_server import configure
configure()
from app.db import Session,User
from app.auth import hasher
import os
with Session.begin() as s:
 for role in ("review","member"):
  name=role+os.environ["TEST_TAG"]
  s.add(User(name=name,email=name+"@example.org",admin=role=="review",password=hasher.hash(os.environ["TEST_PASS"])))
`,
    ],
    {
      cwd: "../backend",
      env: { ...process.env, TEST_TAG: who, TEST_PASS: password },
    },
  );
  const user = await browser.newPage();
  const api = baseURL + "/api/v1/";
  const headers = { "X-Sieve": "1" };
  const post = async (p, url, data) => {
    const res = await p.request.post(api + url, { headers, data });
    expect(res.ok(), url).toBeTruthy();
    return res.json();
  };
  const load = async (path) =>
    (await page.request.get(api + "firewall/" + path)).json();
  await post(user, "auth/login", {
    email: "member" + who + "@example.org",
    password,
  });
  await post(page, "auth/login", {
    email: "review" + who + "@example.org",
    password,
  });
  const uid = (await (await user.request.get(api + "auth/me")).json()).id;
  const doc = await (
    await user.request.post(api + "documents", {
      headers,
      multipart: {
        file: {
          name: who + ".txt",
          mimeType: "text/plain",
          buffer: Buffer.from("Synthetic library entry on " + who),
        },
      },
    })
  ).json();
  const vid = doc.current.id;
  const pid = (await load("purposes")).items.find(
    (x) => x.code === "general",
  ).id;
  const go = async (t) => page.goto(baseURL + "/memory-firewall/" + t);
  const btn = (p, name) => p.getByRole("button", { name, exact: true });
  const choose = (p, name, value) =>
    p.getByRole("combobox", { name, exact: true }).selectOption(value);
  page.on("dialog", (d) =>
    d.accept(d.message().startsWith("Grant hours") ? "1" : "Synthetic " + who),
  );
  await go("purposes");
  await page
    .locator("tbody tr")
    .filter({ hasText: "General Assistance" })
    .first()
    .getByText("Assign", { exact: true })
    .click();
  await choose(page, "User", uid);
  await page
    .locator("form")
    .getByRole("button", { name: "Assign", exact: true })
    .click();
  await expect(page.getByText("Assign purpose saved")).toBeVisible();
  await go("classifications");
  await page.getByLabel("Search records").fill(who);
  await page.getByLabel("Select " + who + ".txt").check();
  await choose(page, "Classification", "Internal");
  await btn(page, "Classify selected (1)").click();
  await expect(page.getByText("Classify saved")).toBeVisible();
  await user.goto(baseURL + "/documents/" + doc.id + "?tab=Firewall");
  await expect(user.getByText(/AI access.*Internal/)).toBeVisible();
  await expect
    .poll(
      async () =>
        (
          await (
            await user.request.get(api + "documents/" + doc.id + "/metadata")
          ).json()
        ).processing,
      { timeout: 75000 },
    )
    .toBe("Completed");
  await post(page, "documents/" + doc.id + "/review", { status: "Approved" });
  const change = async (path, body) =>
    post(page, "firewall/" + path, {
      ...body,
      revision: (await load("settings")).revision,
      confirm: true,
      reason: "Synthetic test",
    });
  const keys: string[] = [];
  try {
    for (const effect of ["ALLOW", "REVIEW_REQUIRED"]) {
      const draft = await change("policies", {
        code: who + effect.toLowerCase(),
        definition: {
          name: who + effect,
          subject: uid,
          document: doc.id,
          purposes: [pid],
          operations: ["MEMORY_VIEW"],
          effect,
          grantable: effect === "REVIEW_REQUIRED",
        },
      });
      await change("policies/" + draft.id + "/publish", {});
      keys.push(draft.id);
    }
    await go("simulator");
    await choose(page, "Subject", uid);
    await choose(page, "Document version", vid);
    await choose(page, "Operation", "MEMORY_VIEW");
    await choose(page, "Purpose", pid);
    await btn(page, "Simulate").click();
    await expect(
      page
        .locator(".fw-facts")
        .getByText("REVIEW_REQUIRED", { exact: true })
        .first(),
    ).toBeVisible();
    await user.goto(baseURL + "/memory-firewall/requests");
    await choose(user, "Document version", vid);
    await choose(user, "Purpose", pid);
    await choose(user, "Operation", "MEMORY_VIEW");
    await user.getByLabel("Business justification").fill("Synthetic test");
    await btn(user, "Submit request").click();
    await expect(user.getByText("Pending", { exact: true })).toBeVisible();
    await go("requests");
    await page
      .locator("tbody tr")
      .filter({ hasText: who })
      .first()
      .getByText("Approve", { exact: true })
      .click();
    await expect(
      page.locator("tbody tr").filter({ hasText: who }).first(),
    ).toContainText("Approved");
    await go("grants");
    await page
      .locator("tbody tr")
      .filter({ hasText: who })
      .first()
      .getByText("Revoke", { exact: true })
      .click();
    await expect(
      page.locator("tbody tr").filter({ hasText: who }).first(),
    ).toContainText("Revoked");
    await user.goto(baseURL + "/ai-workspace");
    await choose(user, "Purpose", pid);
    await go("settings");
    await choose(page, "Pause", "Classification");
    await choose(page, "Target", "Restricted");
    await btn(page, "Activate restriction").click();
    await page
      .locator("tbody tr")
      .filter({ hasText: who })
      .first()
      .getByText("Release", { exact: true })
      .click();
    await expect(
      page.locator("tbody tr").filter({ hasText: who }).first(),
    ).toContainText("Released");
  } finally {
    const settings=await load("settings")
    for(const event of settings.emergencies.filter(x=>x.reason==="Synthetic "+who&&!x.released))
      await change("emergency/"+event.id+"/release",{})
    for (const key of keys) await change("policies/" + key + "/disable", {});
    await user.close();
  }
});
