// Test the exact static files without a network dependency.
const path = require("node:path");
const assert = require("node:assert/strict");
module.exports = async function(browser) {
  const page = await browser.newPage();
  const errors=[];
  page.on("pageerror", error => errors.push(error.message));
  const files = {"/":"showcase/index.html","/lab.js":"showcase/lab.js","/rose.css":"showcase/rose.css",
    "/models.json":"showcase/models.json","/data/session.csv":"data/session.csv"};
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    const file = files[url.pathname];
    if (url.hostname !== "demo.test" || !file) return route.abort();
    return route.fulfill({path:path.resolve(__dirname,"..",file)});
  });
  await page.goto("http://demo.test/");
  await page.waitForSelector("#play:enabled");
  assert.equal(await page.textContent("#speed_kph0"),"91.0");
  assert.equal(await page.textContent("#clock"),"17.0 s");
  await page.click("#play");
  await page.waitForFunction(() => Number(document.querySelector("#cursor").value) > 35);
  await page.click("#focus");
  assert.equal(await page.inputValue("#cursor"),"34");
  await page.click('[data-channel="brake_pct"]');
  assert.equal(await page.textContent("#unit"),"%");
  await page.fill("#cursor","120");
  assert.equal(await page.textContent("#clock"),"60.0 s");
  assert.equal(await page.textContent("#stop"),"After lap 4");
  await page.uncheck("#sc");
  assert.equal(await page.textContent("#stop"),"After lap 5");
  await page.uncheck("#wet");
  assert.equal(await page.textContent("#stop"),"After lap 6");
  await page.check("#sc");
  assert.match(await page.textContent("#reason"),/fresh softs/);
  for (const width of [320,390,768,1024,1440]) {
    await page.setViewportSize({width,height:850});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  }
  assert.deepEqual(errors,[]);
  await page.close();
};
