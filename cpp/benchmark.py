"""End-to-end local CLI timing, including startup, CSV parsing and JSON serialisation."""
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from check import compare, PROGRAM, ROOT, HEADER

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "fixture.csv"
        with data.open("w", newline="") as stream:
            stream.write(HEADER)
            for i in range(100_000):
                stream.write(f"{1+i//1000},{i/10:.1f},{80+i%220},50,0,5\n")
        compare(data)
        commands = {
            "C++": [PROGRAM, data],
            "Python": [sys.executable, "-m", "motorsport.telemetry", data],
        }
        results = {name: [] for name in commands}
        for cycle in range(8):
            for name in list(commands)[::1 if cycle % 2 == 0 else -1]:
                start = time.perf_counter()
                subprocess.run(commands[name], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                if cycle:
                    results[name].append((time.perf_counter()-start)*1000)
        print(f"100,000 rows, 100 laps, {data.stat().st_size} bytes")
        for name, times in results.items():
            print(name, "ms", [round(t, 2) for t in times], "median", round(statistics.median(times), 2))
