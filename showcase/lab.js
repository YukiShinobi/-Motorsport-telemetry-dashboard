"use strict";
// This public reader accepts only the fixed 2 Hz synthetic fixture.
const $ = id => document.getElementById(id);
const channels = {speed_kph:"Speed", throttle_pct:"Throttle", brake_pct:"Brake", gear:"Gear"};
let laps, models, timer, channel = "speed_kph";
const cursor = $("cursor");
const time = i => i / 2;
const x = i => 50 + i * 6;
const y = value => 257 - 245 * value / (channel === "speed_kph" ? 300 : 100);

function readDemo(text) {
  const [head,...lines] = text.trim().split(/\r?\n/);
  const keys = head.split(",");
  if (head !== "lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear" || lines.length !== 242)
    throw Error("Unexpected demo");
  const rows = lines.map((line,i) => {
    const values = line.split(",").map(Number);
    if (values.length !== 6 || !values.every(Number.isFinite) ||
        values[0] !== (i < 121 ? 1 : 2) || values[1] !== time(i)) throw Error("Irregular demo");
    return Object.fromEntries(keys.map((key,k) => [key,values[k]]));
  });
  return [rows.slice(0,121),rows.slice(121)];
}

function inspect() {
  const index = Number(cursor.value);
  const rows = laps.map(lap => lap[index]);
  const delta = rows[0].speed_kph - rows[1].speed_kph;
  $("delta").textContent = (delta > 0 ? "+" : "") + delta.toFixed(1);
  $("clock").textContent = time(index).toFixed(1) + " s";
  cursor.setAttribute("aria-valuetext",$("clock").textContent);
  $("marker").setAttribute("x1",x(index));
  $("marker").setAttribute("x2",x(index));
  rows.forEach((row,i) => {
    const dot = $("dot" + (i+1));
    dot.setAttribute("cx",x(index));
    dot.setAttribute("cy",y(row[channel]));
    for (const key of Object.keys(channels)) {
      $(key+i).textContent = key === "speed_kph" ? row[key].toFixed(1) : row[key] + (key === "gear" ? "" : "%");
    }
  });
}

function draw() {
  const compact = window.innerWidth <= 560;
  const max = channel === "speed_kph" ? 300 : 100;
  $("unit").textContent = max === 300 ? "KM/H" : "%";
  $("chart").setAttribute("aria-label",channels[channel]+" over 60 seconds for laps 01 and 02");
  $("chart").setAttribute("preserveAspectRatio",compact ? "none" : "xMidYMid meet");
  let grid = "";
  for (let i=0;i<=4;i++) {
    const v = max*i/4;
    grid += '<line x1="50" x2="770" y1="'+y(v)+'" y2="'+y(v)+'"/>';
    grid += '<text x="38" text-anchor="end" y="'+(y(v)+5)+'">'+v+'</text>';
  }
  for (let t=0;t<=60;t+=compact ? 15 : 10)
    grid += '<text x="'+x(t*2)+'" text-anchor="middle" y="291">'+t+'s</text>';
  $("grid").innerHTML = grid;
  laps.forEach((lap,i) => {
    const path = lap.map((row,j) => (j ? "L" : "M") + x(j)+" "+y(row[channel])).join(" ");
    $("line"+(i+1)).setAttribute("d",path);
    if (!i) $("area").setAttribute("d",path+" L770 257 L50 257 Z");
  });
  inspect();
}

function pause() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "▶ Play";
}
function focusMinimum() {
  pause();
  cursor.value = laps[0].reduce((best,row,i) => row.speed_kph < laps[0][best].speed_kph ? i : best,0);
  inspect();
}
function showPlan() {
  const wet = $("wet").checked, sc = $("sc").checked;
  const [winner,other] = models[(wet ? "wet" : "dry") + (sc ? "-sc" : "-green")];
  const stop = winner.stops[0];
  const tyre = winner.compounds[1] === "inter" ? "intermediates" : "fresh softs";
  $("stop").textContent = "After lap "+stop;
  $("stints").replaceChildren();
  for (let i=1;i<=12;i++) {
    const box = document.createElement("span");
    box.textContent = i;
    box.className = i > stop ? "next" : i === stop ? "pit" : "";
    box.title = "Lap " + i + " · " + (i > stop ? tyre : "soft") + (i === stop ? " · pit at end" : "");
    $("stints").append(box);
  }
  $("reason").textContent = "Switch from softs to "+tyre+". " +
    (sc ? "The safety car cuts pit loss from 21 to 10 seconds. " : "A stop costs 21 seconds. ") +
    "One stop beats two by " + (other.gap_ms/1000).toFixed(2)+" s.";
}
async function load() {
  const [samples,plans] = await Promise.all([fetch("../data/session.csv"), fetch("./models.json")]);
  if (!samples.ok || !plans.ok) throw Error("Missing assets");
  laps = readDemo(await samples.text());
  models = await plans.json();
  for (const [key,label] of Object.entries(channels)) {
    const row = $("values").insertRow();
    row.insertCell().textContent = label;
    for (let i=0;i<2;i++) row.insertCell().id = key+i;
  }
  $("play").onclick = () => {
    if (timer) return pause();
    if (cursor.value === cursor.max) cursor.value = 0;
    const start = performance.now(), initial = Number(cursor.value);
    $("play").textContent = "Ⅱ Pause";
    timer = setInterval(() => {
      cursor.value = Math.min(120,initial + Math.floor((performance.now()-start)/50));
      inspect();
      if (cursor.value === cursor.max) pause();
    },50);
  };
  $("focus").onclick = focusMinimum;
  cursor.oninput = () => { pause(); inspect(); };
  $("chart").onclick = event => {
    const rect = $("chart").getBoundingClientRect();
    pause();
    cursor.value = Math.round(((event.clientX - rect.left) * 800/rect.width - 50)/6);
    inspect();
  };
  const tabs = document.querySelectorAll("[data-channel]");
  for (const tab of tabs) tab.onclick = () => {
    for (const item of tabs) item.setAttribute("aria-pressed",item===tab);
    channel = tab.dataset.channel;
    draw();
  };
  window.addEventListener("resize",draw);
  $("sc").onchange = $("wet").onchange = showPlan;
  showPlan();
  draw();
  cursor.disabled = $("play").disabled = $("focus").disabled = false;
}
load().catch(() => { $("error").hidden = false; });
