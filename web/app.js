"use strict";
const $ = id => document.getElementById(id);
let data = null;
let requestId = 0;
const fmt = value => value === null ? "—" : Number(value).toLocaleString(undefined, {maximumFractionDigits: 2});
function element(tag, text, parent) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (parent) parent.append(node);
  return node;
}
function chart(target, key, unit, first, second) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 700 250");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${unit} by seconds since first recorded sample. Exact values appear in the sample table; choose either lap as primary to inspect it.`);
  const add = (tag, attrs, text) => {
    const node = document.createElementNS(ns, tag);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    if (text !== undefined) node.textContent = text;
    svg.append(node); return node;
  };
  const all = [...first, ...second];
  const maxY = key === "speed_kph" ? all.reduce((maximum, sample) => Math.max(maximum, sample[key]), 1) * 1.1 : 100;
  const duration = rows => rows.length ? rows.at(-1).elapsed_s - rows[0].elapsed_s : 0;
  const maxX = Math.max(1, duration(first), duration(second));
  for (let i = 0; i <= 4; i++) {
    const y = 20 + i * 45;
    add("line", {x1:60,y1:y,x2:680,y2:y,class:"grid"});
    add("text", {x:52,y:y+4,"text-anchor":"end"}, fmt(maxY*(1-i/4)));
    add("text", {x:60+i*155,y:222,"text-anchor":"middle"},fmt(maxX*i/4));
  }
  add("text", {x:60,y:12}, unit);
  add("text", {x:370,y:245,"text-anchor":"middle"}, "Seconds since first recorded sample");
  [first,second].forEach((rows,index) => {
    // Limit rendered points for responsiveness, but retain every sample in statistics.
    const stride = Math.max(1, Math.ceil(rows.length / 2000));
    rows.forEach((row,i) => {
      if (i % stride && i !== rows.length-1) return;
      const dot = add("circle", {cx:60+(row.elapsed_s-rows[0].elapsed_s)/maxX*620,
        cy:200-row[key]/maxY*180,r:index?3:4,fill:index?"#73b7ff":"#b3ff62",opacity:.85});
      const title=document.createElementNS(ns,"title");
      title.textContent=`Lap ${row.lap}; session ${fmt(row.elapsed_s)} s; ${fmt(row[key])} ${unit}`;
      dot.append(title);
    });
  });
  const marker = add("line", {y1:20,y2:200,stroke:"#fff","stroke-dasharray":"4 3",opacity:.75});
  $(target).replaceChildren(svg);
  return time => {
    const x = 60 + time / maxX * 620;
    marker.setAttribute("x1", x);
    marker.setAttribute("x2", x);
  };
}
// Binary search for the first comparison sample at or after relative time t.
function matchSpeed(rows, t, interpolate) {
  if (!rows.length) return null;
  const relative = i => rows[i].elapsed_s - rows[0].elapsed_s;
  let lo = 0, hi = rows.length;
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (relative(mid) < t) lo = mid + 1;
    else hi = mid;
  }
  for (const i of [lo, lo - 1]) {
    if (rows[i] && Math.abs(relative(i) - t) < 1e-8)
      return {speed:rows[i].speed_kph, method:"exact"};
  }
  if (!interpolate || !lo || lo === rows.length) return null;
  const gap = rows[lo].elapsed_s - rows[lo - 1].elapsed_s;
  if (gap > 1) return null;
  const start = rows[lo - 1].speed_kph;
  return {speed:start + (rows[lo].speed_kph - start) * (t - relative(lo - 1)) / gap,
          method:"estimated"};
}

function comparisonCSV(first, second, interpolate) {
  const lines = ["primary_lap,comparison_lap,relative_s,primary_kph,comparison_kph,delta_kph,method"];
  for (const row of first) {
    const t = row.elapsed_s - first[0].elapsed_s;
    const peer = matchSpeed(second, t, interpolate);
    lines.push([row.lap, second[0].lap, t, row.speed_kph, peer?.speed ?? "",
                peer ? row.speed_kph - peer.speed : "", peer?.method ?? "missing"].join(","));
  }
  return lines.join("\n") + "\n";
}

function render() {
  if (!data) return;
  const a=Number($("primary").value);
  if ($("comparison").value === String(a)) {
    $("comparison").value = String(data.laps.find(lap=>lap.lap!==a)?.lap ?? "");
  }
  const b=Number($("comparison").value);
  for (const option of $("comparison").options) option.disabled = option.value === String(a);
  $("legendA").textContent = "● Lap " + a;
  $("legendB").textContent = b ? "● Lap " + b : "";
  const first=data.samples.filter(s=>s.lap===a), second=data.samples.filter(s=>s.lap===b);
  const stats=data.laps.find(s=>s.lap===a), other=data.laps.find(s=>s.lap===b);
  $("metrics").replaceChildren();
  for (const [label,key,unit] of [["MINIMUM SPEED","min_speed_kph","km/h"],["MAXIMUM SPEED","max_speed_kph","km/h"],["SAMPLED MEAN","sample_mean_speed_kph","km/h"],["RECORDED SPAN","sample_span_s","s"],
      ["COVERED TIME","covered_s","s"],["EXCLUDED GAPS","excluded_gaps",""],
      ["EST. DISTANCE","estimated_distance_m","m"],["TIME MEAN","time_mean_speed_kph","km/h"]]) {
    const card=element("article","",$("metrics"));card.className="metric";
    element("p",label,card);element("strong",`${fmt(stats[key])} ${unit}`,card);
    element("small",other?`Comparison: ${fmt(other[key])} ${unit}`:"No comparison selected",card);
  }
  const markers = [
    chart("speed-chart","speed_kph","km/h",first,second),
    chart("throttle-chart","throttle_pct","% throttle",first,second),
    chart("brake-chart","brake_pct","% brake",first,second)
  ];
  const cursor = $("cursor");
  cursor.max = first.length - 1;
  cursor.value = first.findIndex(row => row.speed_kph === stats.min_speed_kph);
  const inspect = () => {
    const row = first[Number(cursor.value)];
    const t = row.elapsed_s - first[0].elapsed_s;
    const peer = matchSpeed(second, t, $("matching").value === "linear");
    markers.forEach(move=>move(t));
    const values = [fmt(t)+" s", fmt(row.speed_kph)+" km/h", "Gear "+row.gear,
                    "Throttle "+fmt(row.throttle_pct)+"%", "Brake "+fmt(row.brake_pct)+"%"];
    if (peer) {
      const delta = row.speed_kph - peer.speed;
      values.push("vs lap "+b+"  "+(delta>0?"+":"")+fmt(delta)+" km/h ("+peer.method+")");
    } else if (b) values.push("No matching timestamp");
    $("reading").textContent = values.join("   ·   ");
  };
  $("matching").disabled = $("export").disabled = !b;
  $("matching").onchange = inspect;
  $("export").onclick = () => {
    if (!b) return;
    const csv = comparisonCSV(first, second, $("matching").value === "linear");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([csv], {type:"text/csv"}));
    link.download = "lap-" + a + "-vs-" + b + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };
  cursor.oninput = inspect;
  inspect();
  $("samples").replaceChildren();
  for (const sample of first.slice(0,500)) {
    const row=element("tr","",$("samples"));
    for (const key of ["lap","elapsed_s","speed_kph","throttle_pct","brake_pct","gear"]) element("td",fmt(sample[key]),row);
  }
  $("table-caption").textContent=`Lap ${a}: showing ${Math.min(first.length,500)} of ${first.length} samples. Charts show up to approximately 2,000 points per lap; statistics use all samples.`;
}
async function load(file) {
  const id=++requestId;
  $("status").className="";$("status").textContent="Loading and validating telemetry…";
  try {
    if(file && (!file.size || file.size>2*1024*1024)) throw Error("Choose a non-empty CSV under 2 MiB.");
    const response=await fetch(file?"/api/import":"/api/telemetry",file?{method:"POST",headers:{"Content-Type":"text/csv"},body:file}:{});
    const result=await response.json();
    if(!response.ok) throw Error(result.error || "Could not load telemetry");
    if(id!==requestId) return;
    data=result;
    for(const name of ["primary","comparison"]) {
      $(name).replaceChildren();
      if(name==="comparison") {const option=element("option","None",$(name));option.value="";}
      for(const lap of data.laps) {const option=element("option",`Lap ${lap.lap}`,$(name));option.value=lap.lap;}
      $(name).disabled=false;
    }
    if(data.laps.length>1) $("comparison").value=data.laps[1].lap;
    $("source").textContent=data.source==="synthetic"?"SYNTHETIC DEMO DATA":"UPLOADED DATA / UNVERIFIED";
    $("status").textContent=`${data.samples.length} samples · ${data.laps.length} laps loaded`;
    $("content").hidden=false;render();
  } catch(error) {
    if(id!==requestId) return;
    $("status").className="error";
    $("status").textContent=`${error.message}${data?" Previous dataset remains displayed.":" Try loading the demo again."}`;
  }
}
$("primary").addEventListener("change",render);
$("comparison").addEventListener("change",render);
$("file").addEventListener("change",event=>{const file=event.target.files[0];event.target.value="";if(file)load(file);});
$("reset").addEventListener("click",()=>{$("file").value="";load();});
load();
