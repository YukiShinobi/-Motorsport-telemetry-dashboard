// Run with Playwright available and dashboard running on localhost:8765.
const { chromium } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
 const browser = await chromium.launch({headless:true, ...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH}:{}), args:['--no-sandbox']});
 try {
  await require("./check_showcase.cjs")(browser);
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('http://127.0.0.1:8765');
  await page.waitForSelector('#content:not([hidden])');
  assert.match(await page.locator('#status').textContent(), /242 samples/);
  assert.equal(await page.locator('svg').count(),3);
  assert.match(await page.locator('#metrics').textContent(),/91 km\/h/);
  assert.match(await page.textContent('#metrics'), /MIN ACCELERATION-17 m\/s²/);
  assert.match(await page.textContent('#metrics'), /BRAKING DISTANCE1,?415.14 m/);
  assert.match(await page.textContent('#reading'), /17 s/);
  assert.match(await page.textContent("#matches"), /121 exact · 0 estimated · 0 missing/);
  assert.match(await page.textContent("#reading"), /% on lap 2/);
  assert.match(await page.textContent("#table-caption"), /up .* down vs/);
  await page.selectOption("#braking","8");
  assert.equal(await page.inputValue("#cursor"),"8");
  assert.match(await page.textContent("#reading"), /4 s .*Brake 10%/);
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
  assert.equal(await page.isDisabled('#export'),true);
  const irregular = 'lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear\n' +
    '1,0,90,20,0,3\n1,0.5,50,10,0,2\n1,2,75,10,0,3\n1,5,80,10,0,3\n' +
    '2,10,20,10,0,1\n2,11,60,10,0,2\n2,13,70,20,0,2\n';
  await page.locator('#file').setInputFiles({name:'grid.csv',mimeType:'text/csv',buffer:Buffer.from(irregular)});
  await page.waitForFunction(()=>document.querySelector('#status').textContent.includes('7 samples'));
  assert.match(await page.textContent('#metrics'),/TIME MEAN70 km\/h/);
  assert.match(await page.textContent('#reading'),/No matching/);
  await page.selectOption('#matching','linear');
  assert.match(await page.textContent('#reading'),/\+10 km\/h \(estimated\)/);
  assert.match(await page.textContent("#matches"), /1 exact · 1 estimated · 2 missing/);
  assert.match(await page.textContent("#matches"), /Shared time 0.5 s .*difference \+40 km/);
  assert.match(await page.textContent("#reading"), /Comparison inputs unavailable/);
  assert.equal(await page.isDisabled("#braking"),true);
  const [download] = await Promise.all([page.waitForEvent('download'),page.click('#export')]);
  const csv = require('node:fs').readFileSync(await download.path(),'utf8');
  assert.deepEqual(csv.trim().split('\n').slice(1), ['1,2,0,90,20,70,exact',
    '1,2,0.5,50,40,10,estimated','1,2,2,75,,,missing','1,2,5,80,,,missing']);
  const extra = await page.evaluate(() => {
    const rows = (...points) => points.map(([elapsed_s,speed_kph]) => ({elapsed_s,speed_kph,brake_pct:100}));
    const a = rows([0,0],[1,100],[3,50],[4,50]);
    const b = rows([4,0],[4.5,50],[5,100],[7,30],[8,30]);
    return [sharedPace(a,b), sharedPace(b,a), sharedPace(a,b.slice(0,1)), brakeStarts(a)];
  });
  assert.deepEqual(extra,[{covered:2,delta:10},{covered:2,delta:-10},{covered:0,delta:null},[0,2]]);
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
