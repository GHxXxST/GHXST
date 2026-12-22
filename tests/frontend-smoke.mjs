import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const { chromium } = require("/tmp/ghxst-e2e/node_modules/playwright");

const base = process.env.GHXST_URL || "https://ghxst-workspace.onrender.com";
const browser = await chromium.launch({ headless: true });
const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 1 });
const failures = [];
try {
  page.on("pageerror", error => failures.push(error.message));
  await page.goto(base, { waitUntil: "networkidle", timeout: 90000 });
  await page.locator("#message").waitFor({ state: "visible" });
  await page.waitForFunction(() => document.querySelector("#topStatus")?.textContent === "ONLINE", null, { timeout: 30000 });

  const marker = "UI_SMOKE_OK";
  await page.locator("#message").fill("Reply with exactly " + marker);
  await page.locator("#send").click();
  await page.waitForFunction((value) => [...document.querySelectorAll(".msg.assistant .bubble")].some(el => el.textContent.includes(value)), marker, { timeout: 90000 });
  console.log("PASS: mobile chat send and assistant reply rendered");

  await page.locator("#featuresToggle").click();
  await page.locator("#menuEvolve").click();
  await page.locator("#evolveGoal").waitFor({ state: "visible" });
  await page.locator("#evolveGoal").fill("Automated browser verification: confirm Evolve goal persistence");
  await page.locator("#evolveCreate").click();
  await page.waitForFunction(() => document.querySelector("#evolveResult")?.textContent.includes("SAVED GOAL"), null, { timeout: 90000 });
  const evolveText = await page.locator("#evolveResult").textContent();
  if (evolveText.includes("\\n\\n")) throw new Error("Evolve result contains literal escaped newline sequences");
  console.log("PASS: Evolve goal created and displayed");

  await page.locator("#evolveClose").click();
  const before = await page.locator(".msg.assistant .bubble").count();
  await page.locator("#fileInput").setInputFiles({
    name: "ghxst-smoke.png",
    mimeType: "image/png",
    buffer: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAeklEQVR4nO3PUQkAIBTAwJfJsKYzjCH8OITBAtxm7fN1wwUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWNKAFDWhBA1rQgBY0oAUNaEEDWtCAFjSgBQ1oQQNa0IAWPHYBrP5BhyzNGZkAAAAASUVORK5CYII=", "base64")
  });
  await page.locator("#message").fill("Describe the attached image briefly.");
  await page.locator("#send").click();
  await page.waitForFunction((count) => document.querySelectorAll(".msg.assistant .bubble").length > count, before, { timeout: 90000 });
  const last = await page.locator(".msg.assistant .bubble").last().textContent();
  if (!last || last.includes("could not complete that message")) throw new Error("Image upload failed: " + last);
  console.log("PASS: image upload displayed a successful assistant response");

  await page.locator("#featuresToggle").click();
  await page.locator('[data-open="studio"]').click();
  await page.waitForFunction(() => document.querySelector("#creativeNotice")?.textContent.includes("disabled"), null, { timeout: 30000 });
  if (!(await page.locator("#generateImage").isDisabled())) throw new Error("Image generation should remain disabled until explicitly enabled");
  console.log("PASS: Creative Studio reports image generation locked without enabling paid usage");

  if (failures.length) throw new Error("Browser JavaScript errors: " + failures.join("; "));
  console.log("PASS: no uncaught frontend JavaScript errors");
} finally {
  await browser.close();
}
