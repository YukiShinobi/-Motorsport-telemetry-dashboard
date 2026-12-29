# Historical-format telemetry round trip

This rehearsal converts invented OpenF1-format rows, opens an HTTP replay, disconnects after event 2 and resumes via `Last-Event-ID`. The Python dashboard imports the downloaded CSV via HTTP and the C++ engine independently reads the same file. The [public telemetry demo](https://yuki-motorsport-lab.vercel.app/) is a separate browser showcase.

Run from the dashboard repository root using the [replay revision pinned in the workflow](https://github.com/YukiShinobi/Live-telemetry-system/tree/b12b3c4cdac4212894ef40b85a14eae5e48d1684).

```sh
g++ -std=c++17 -O3 -Wall -Wextra -Wpedantic -Werror cpp/telemetry.cpp -o /tmp/telemetry
python3 integration/check_replay.py ../Live-telemetry-system /tmp/telemetry
```

Six rows should survive the import. Missing brake data and the row at the end of the final timed lap are counted separately. The two HTTP streams must collectively yield IDs 1–6 in order with unchanged readings. A stale download must be refused. The valid download must match the converted CSV byte for byte. Both engines must agree on both lap summaries. On lap 1, two half-second intervals contribute 7.5 m and 5 m. The 3.5-second gap contributes neither distance nor covered time, so the displayed result is **12.5 m over 1.0 s**.

The GitHub check pins the replay revision so changes there get a deliberate compatibility review. Everything runs locally after checkout, using synthetic rows and loopback HTTP. No official F1 recording is included. This AI-assisted integration check exercises the import, streaming and batch review path without making a claim about real network performance or full-lap distances.
