"""Build the static README preview from the same data that feeds the dashboard."""
from pathlib import Path
import csv

root = Path(__file__).resolve().parents[1]
with (root / 'data/session.csv').open() as handle:
    rows = list(csv.DictReader(handle))

svg = ['''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 980 334" role="img" aria-label="Two synthetic lap speed traces over 60 seconds">
<rect width="980" height="334" fill="#0d141e"/>
<g font-family="system-ui, sans-serif" fill="#b0c1d2" font-size="13">
<text x="36" y="41" font-size="22" font-weight="bold" fill="#f4f9ff">Speed trace</text>
<text x="36" y="66">km/h · synthetic samples</text>
<text x="758" y="42" fill="#b3ff62">● Lap 1</text>
<text x="854" y="42" fill="#73b7ff">● Lap 2</text>''']
for value in (100, 150, 200, 250, 300):
    y = 286 - (value - 50) * 0.8
    svg.append(f'<path d="M80 {y} H940" stroke="#2c3948"/><text x="35" y="{y+4}">{value}</text>')
for t in range(0,61,10):
    x = 80+t*860/60
    svg.append(f'<text x="{x:.1f}" y="305" text-anchor="middle">{t} s</text>')
for lap, colour in [('1','#b3ff62'),('2','#73b7ff')]:
    trace = [row for row in rows if row['lap'] == lap]
    for row in trace:
        x = 80 + (float(row['elapsed_s']) - float(trace[0]['elapsed_s'])) * 860/60
        y = 286 - (float(row['speed_kph']) - 50)*0.8
        svg.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.7" fill="{colour}"/>')
svg.append('</g></svg>')
(root / 'preview.svg').write_text('\n'.join(svg) + '\n')
