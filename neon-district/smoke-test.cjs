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
    const response = await page.goto("http://127.0.0.1:8080/neon-district/?quality=low", {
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
    await page.waitForFunction(() => window.__NEON_DISTRICT_STATS?.drawCalls > 0, null, { timeout: 15000 });
    const rendererStats = await page.evaluate(() => window.__NEON_DISTRICT_STATS);
    assert(rendererStats.triangles > 1000, "Scene did not render enough geometry.");
    assert(rendererStats.buildings > 20, "City block generation appears incomplete.");
    assert(rendererStats.traffic >= 10, "Traffic population is too low.");
    assert(rendererStats.collectibles === 12, "Expected all twelve pulse shards.");
    assert(rendererStats.pedestrians >= 8, "Expected stylised pedestrian activity in the city.");
    assert(rendererStats.drawCalls < 1200, "Renderer draw calls exceeded the target budget.");

    assert.equal(await page.locator("#boostFill").count(), 1, "Boost energy meter is missing.");
    assert.equal(await page.locator("#shardCount").count(), 1, "Shard counter is missing.");
    assert.equal(await page.locator("#pauseButton").count(), 1, "Pause button is missing.");
    assert.equal(await page.locator("#qualityValue").count(), 1, "Adaptive graphics indicator is missing.");

    await page.click("#startButton");
    await page.waitForFunction(() => window.__NEON_DISTRICT_GAME_STARTED === true, null, { timeout: 10000 });
    await page.waitForFunction(() => document.querySelector("#hud")?.hidden === false, null, { timeout: 10000 });

    await page.keyboard.press("r");
    await page.waitForTimeout(150);

    await page.keyboard.down("w");
    await page.waitForFunction(() => window.__NEON_DISTRICT_INPUT_STATE?.throttle === 1, null, { timeout: 5000 });
    await page.waitForTimeout(1800);
    await page.keyboard.up("w");
    await page.waitForTimeout(250);
    const speed = Number(await page.locator("#speedValue").innerText());
    const inputDiagnostic = await page.evaluate(() => window.__NEON_DISTRICT_INPUT_STATE);
    assert(speed > 0, "Vehicle did not accelerate when W was held. Input state: " + JSON.stringify(inputDiagnostic));

    await page.keyboard.down("Space");
    await page.waitForFunction(() => window.__NEON_DISTRICT_BOOST_STATE?.inputBoost === true, null, { timeout: 5000 });
    await page.waitForFunction(() => Number(window.__NEON_DISTRICT_BOOST_STATE?.score || 0) > 0, null, { timeout: 5000 });
    await page.keyboard.up("Space");
    await page.waitForTimeout(250);
    const boostDiagnostic = await page.evaluate(() => window.__NEON_DISTRICT_BOOST_STATE);
    const pulseScore = Number(await page.locator("#pulseScore").innerText());
    const boostWidth = Number(await page.locator("#boostFill").evaluate(el => el.style.width.replace("%", "")));
    assert(boostDiagnostic.score > 0, "Pulse boost did not increase the underlying score: " + JSON.stringify(boostDiagnostic));
    assert(boostDiagnostic.energy < 100, "Pulse boost did not consume energy: " + JSON.stringify(boostDiagnostic));
    assert(pulseScore > 0, "HUD did not display the updated pulse score.");
    assert(boostWidth < 100, "HUD did not display the spent boost energy.");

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

    await page.click("#garageButton");
    const expectedDesigns = [
      ["1", "VORTEX"],
      ["2", "TITAN"],
      ["3", "AERO"],
      ["0", "PULSE GT"]
    ];
    for (const [index, design] of expectedDesigns) {
      await page.locator(`#garageChoices [data-car="${index}"]`).click();
      const actualDesign = await page.evaluate(() => window.__NEON_DISTRICT_VEHICLE_DESIGN);
      assert.equal(actualDesign, design, `Expected distinct vehicle model ${design}, got ${actualDesign}`);
    }
    await page.click("#closeGarage");

    await page.selectOption("#weatherSelect", "clear");
    assert.equal(await page.locator("#weatherSelect").inputValue(), "clear", "Weather selector failed.");

    await page.click("#pauseButton");
    assert.equal(await page.locator("#pauseOverlay").evaluate(el => el.hidden), false, "Pause button did not pause the game.");
    await page.click("#resumeButton");
    assert.equal(await page.locator("#pauseOverlay").evaluate(el => el.hidden), true, "Resume button did not close the pause menu.");

    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForFunction(() => window.__NEON_DISTRICT_TOUCH_STATE?.width === 390, null, { timeout: 5000 });
    await page.waitForFunction(() => window.__NEON_DISTRICT_TOUCH_STATE?.shouldShow === true && window.__NEON_DISTRICT_TOUCH_STATE?.hidden === false, null, { timeout: 5000 });
    const touchDiagnostic = await page.evaluate(() => window.__NEON_DISTRICT_TOUCH_STATE);
    assert.equal(await page.locator("#touchControls").evaluate(el => el.hidden), false, "Touch controls did not appear at mobile width: " + JSON.stringify(touchDiagnostic));
    assert(await page.locator("#touchControls button").count() >= 5, "Mobile driving controls are incomplete.");
    await page.setViewportSize({ width: 1440, height: 900 });

    assert.deepEqual(importantFailedRequests, [], "A critical module or car asset failed to load.");
    assert.deepEqual(pageErrors, [], "Browser reported unhandled JavaScript errors.");

    console.log("NEON_DISTRICT_BROWSER_SMOKE_PASS", JSON.stringify({ ...initial, speedAfterAccelerationUnits: speed, pulseScore, boostEnergyRemainingPercent: boostWidth }));
  } finally {
    await browser.close();
  }
})().catch(error => {
  console.error("NEON_DISTRICT_BROWSER_SMOKE_FAIL", error);
  process.exitCode = 1;
});
