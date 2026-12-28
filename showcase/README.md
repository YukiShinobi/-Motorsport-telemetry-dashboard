> **Demo scope:** [The public motorsport demo](https://yuki-motorsport-lab.vercel.app/) is the published showcase. Local checkout and browser checks are the reproducible way to inspect source changes; new capabilities on open engineering PRs have not been published by this documentation update.

# Public demonstration

Serve the dashboard repository root locally with `python -m http.server 8000 --bind 127.0.0.1`. Open [the demo](http://127.0.0.1:8000/showcase/). The main Python dashboard and this static demo are independent.

The public site uses an explicit five-file allowlist. Put index.html, rose.css, lab.js and models.json from this directory at the site root and the tracked **synthetic** data/session.csv at /data/session.csv. Never publish a full checkout, local imports, server files, a database or credentials. No installation, APIs or environment variables are required.

The display assumes the two bundled synthetic laps with 121 samples each at 2 Hz. Playback advances at 10×. Speed delta is lap 1 minus lap 2 at the same offset from each first sample.

## Reproduce the strategy values

The four cases in models.json come from the [companion simulator](https://github.com/YukiShinobi/Race-strategy-simulator) using synthetic-rain.json. Run this in the simulator directory. Compare the printed JSON with models.json after changing the model. Ledgers are excluded to keep the demo small.

```python
import json
from pathlib import Path
from scenario import optimize

base = json.loads(Path("synthetic-rain.json").read_text())
cases = {}
for weather, rain in [("dry", []), ("wet", base["wet"])]:
    for flag, sc in [("green", []), ("sc", base["safety_car"])]:
        plans = optimize(dict(base, wet=rain, safety_car=sc))
        cases[weather + "-" + flag] = [
            {k: v for k, v in plan.items() if k != "ledger"} for plan in plans
        ]
print(json.dumps(cases, indent=2))
```

The dashboard browser check loads the production files using Playwright routing. It exercises the cursor, playback, channel selection, all four strategies and mobile widths.
