const assert = require("node:assert/strict");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({
    headless: true,
    args: [
      "--no-sandbox",
      "--disable-dev-shm-usage",
      "--enable-webgl",
      "--ignore-gpu-blocklist",
      "--use-gl=angle",
      "--use-angle=swiftshader"
    ]
  });

  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  const pageErrors = [];
  const importantFailedRequests = [];
  page.on("pageerror", error => pageErrors.push(String(error)));
  page.on("requestfailed", request => {
    const url = request.url();
    if (/game\.js|PULSE_GT\.glb|three\.module\.js|GLTFLoader\.js/.test(url)) {
      importantFailedRequests.push({ url, error: request.failure()?.errorText });
    }
  });

  try {
    const response = await page.goto("http://127.0.0.1:8080/neon-district/", {
      waitUntil: "domcontentloaded",
      timeout: 60000
    });
    assert(response && response.ok(), "Game page did not return HTTP 200.");

    await page.waitForFunction(() => window.__NEON_DISTRICT_READY === true, null, { timeout: 90000 });
    await page.waitForFunction(() => window.__NEON_DISTRICT_MODEL_LOADED === true, null, { timeout: 90000 });

    const initial = await page.evaluate(() => ({
      title: document.title,
      canvas: Boolean(document.querySelector("#game")),
      carChoices: document.querySelectorAll("#carChoices [data-car]").length,
      rendererReady: Boolean(document.querySelector("#game")?.getContext("webgl2") || document.querySelector("#game")?.getContext("webgl")),
      modelLoaded: window.__NEON_DISTRICT_MODEL_LOADED
    }));
    assert.match(initial.title, /NEON DISTRICT/i);
    assert.equal(initial.canvas, true);
    assert.equal(initial.carChoices, 4, "Expected four garage choices.");
    assert.equal(initial.rendererReady, true, "WebGL context was not created.");
    assert.equal(initial.modelLoaded, true, "Blender GLB did not load.");

    await page.locator("#startScreen").screenshot({ path: "output/neon-district-browser-smoke.png", timeout: 60000 });

    await page.click("#startButton");
    await page.waitForFunction(() => window.__NEON_DISTRICT_GAME_STARTED === true, null, { timeout: 10000 });
    await page.waitForFunction(() => document.querySelector("#hud")?.hidden === false, null, { timeout: 10000 });

    await page.keyboard.down("w");
    await page.waitForTimeout(1800);
    await page.keyboard.up("w");
    await page.waitForTimeout(250);
    const speed = Number(await page.locator("#speedValue").innerText());
    assert(speed > 0, "Vehicle did not accelerate when W was held.");

    await page.keyboard.press("c");
    assert.match(await page.locator("#cameraButton").innerText(), /HOOD/i, "Camera cycle did not switch to hood view.");

    await page.keyboard.press("v");
    assert.equal(await page.locator("#tourBanner").evaluate(el => el.hidden), false, "Scenic tour did not start.");
    await page.keyboard.press("v");
    assert.equal(await page.locator("#tourBanner").evaluate(el => el.hidden), true, "Scenic tour did not stop.");

    await page.keyboard.press("g");
    assert.equal(await page.locator("#garageOverlay").evaluate(el => el.hidden), false, "Garage did not open.");
    await page.click("#closeGarage");
    assert.equal(await page.locator("#garageOverlay").evaluate(el => el.hidden), true, "Garage did not close.");

    await page.selectOption("#weatherSelect", "clear");
    assert.equal(await page.locator("#weatherSelect").inputValue(), "clear", "Weather selector failed.");

    assert.deepEqual(importantFailedRequests, [], "A critical module or car asset failed to load.");
    assert.deepEqual(pageErrors, [], "Browser reported unhandled JavaScript errors.");

    console.log("NEON_DISTRICT_BROWSER_SMOKE_PASS", JSON.stringify({ ...initial, speedAfterAccelerationUnits: speed }));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error("NEON_DISTRICT_BROWSER_SMOKE_FAIL", error);
  process.exitCode = 1;
});
