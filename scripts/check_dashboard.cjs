// Run with Playwright available and dashboard running on localhost:8765.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
 const browser = await chromium.launch({headless:true, ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH}:{}), args:['--no-sandbox']});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('http://127.0.0.1:8765');
  await page.waitForSelector('#content:not([hidden])');
  assert.match(await page.locator('#status').textContent(), /242 samples/);
  assert.equal(await page.locator('svg').count(),3);
  assert.match(await page.locator('#metrics').textContent(),/91 km\/h/);
  assert.match(await page.textContent('#reading'), /17 s/);
  await page.locator('#cursor').fill('0');
  assert.match(await page.textContent('#reading'), /294 km/);
  await page.selectOption('#primary','2');
  assert.equal(await page.inputValue('#comparison'),'1');
  assert.match(await page.locator('#table-caption').textContent(),/Lap 2/);
  assert.match(await page.locator('#metrics').textContent(),/98.9 km\/h/);
  await page.selectOption('#comparison','');
  assert.match(await page.locator('#metrics').textContent(),/No comparison selected/);
  await page.locator('#file').setInputFiles({name:'bad.csv',mimeType:'text/csv',buffer:Buffer.from('wrong,header\n1,2')});
  await page.waitForFunction(()=>document.querySelector('#status').classList.contains('error'));
  assert.match(await page.locator('#status').textContent(), /Previous dataset remains/);
  assert.match(await page.locator('#table-caption').textContent(), /Lap 2/);
  await page.locator('#file').setInputFiles({name:'valid.csv',mimeType:'text/csv',buffer:Buffer.from('lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n5,0,0,0,0,0\n5,1,40,50,0,1\n')});
  await page.waitForFunction(()=>document.querySelector('#source').textContent.includes('UPLOADED'));
  assert.match(await page.locator('#table-caption').textContent(), /Lap 5/);
  assert.match(await page.locator('#metrics').textContent(), /0 km\/h/);
  await page.click('#reset');
  await page.waitForFunction(()=>document.querySelector('#source').textContent.includes('SYNTHETIC'));
  if(process.env.SCREENSHOT_DIR) await page.screenshot({path:process.env.SCREENSHOT_DIR+'/dashboard-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  if(process.env.SCREENSHOT_DIR) await page.screenshot({path:process.env.SCREENSHOT_DIR+'/dashboard-mobile.png',fullPage:true});
  assert.deepEqual(errors,[]);
  console.log('Browser checks passed: charts, lap selection, comparison, invalid/valid uploads, reset, mobile overflow, no runtime errors.');
 } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
