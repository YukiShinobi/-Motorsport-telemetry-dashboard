# C++ telemetry engine

**How far did the car travel while the sensors were reporting?** A speed reading such as 36 km/h tells you the car was moving at 10 m/s at that instant. If the next reading is three seconds late, assuming constant speed across the whole gap could be misleading.

This standalone C++17 command-line project works with the [dashboard](../) and [replay server](https://github.com/YukiShinobi/Live-telemetry-system) CSV format. It reads each row once, keeps a summary per lap, and emits JSON only after validating the whole file. The browser continues to use Python. This is an AI-assisted student project using synthetic data.

## Build and reproduce

Run these commands in the repository root. The tests require Python 3.10+ and a compiler with C++17 floating-point support in std::from_chars.

```sh
g++ -std=c++17 -O3 -Wall -Wextra -Wpedantic -Werror cpp/telemetry.cpp -o telemetry
./telemetry data/session.csv
python3 cpp/check.py ./telemetry
python3 cpp/benchmark.py ./telemetry
```

On Windows with MinGW-w64 use `-o telemetry.exe` and run `.\telemetry.exe data\session.csv`. The Python scripts accept the executable path as their first argument.

## Distance and missing data

For adjacent observations in the same lap up to one second apart, average their speeds, divide by 3.6 to convert km/h to m/s, then multiply by the interval in seconds. This estimates distance assuming speed varies linearly over the interval. A longer gap increases `excluded_gaps` and contributes neither time nor distance. One second is a configurable source-code assumption for this 2 Hz demo. Real sensors require a threshold based on their expected sampling rate.

| Time (s) | Speed (km/h) | Added distance (m) | Reason |
| ---: | ---: | ---: | --- |
| 0 | 36 | 0 | First sample |
| 1 | 36 | 10 | One second observed |
| 4 | 36 | 0 | Three-second gap excluded |
| 5 | 36 | 10 | One second observed |

The example spans five seconds but covers two. The estimate is 20 m, with one missing interval. The same behaviour is checked in `test_missing_interval`. Lap boundaries never contribute distance. These totals cannot establish circuit length or tell which driver won.

## Input contract and verification

Use the exact dashboard header and numeric ranges. The reader accepts plain decimal or scientific notation, optional quotes around individual numbers, and LF or CRLF line endings. It targets the canonical single-line numeric export. General CSV features such as multiline values and alternate separators are outside its scope.

Both readers share the following core fields. The first six are lap number, sample count, sample span, minimum, maximum and sample mean speed. The checks compare these against Python using relative tolerance 1e-10 and absolute tolerance 1e-9. The other core fields are covered seconds, excluded gaps, estimated distance in metres and time-weighted speed in km/h. The last divides integrated distance by covered time and converts back to km/h. A lap with no covered interval returns null for that mean. Hand-calculated cases check the distance estimates, including irregular sampling. Invalid input produces an error on stderr and no partial JSON.

## Historical benchmark before the coverage update · 20 December 2026

100,000 generated rows, 100 laps, 2,071,852 bytes. Linux x86-64, AMD EPYC 9V74 virtualised environment, GCC 14.2.0 with -O3, CPython 3.12.16. Each program ran once to warm up and seven times for measurement, alternating the order. The timer includes process startup, parsing, analysis and JSON output redirected to the null device. Input creation and parity checks ran outside the timer.

| Command | Seven measured runs (ms) | Median (ms) |
| --- | --- | ---: |
| C++ | 12.77, 12.21, 12.81, 12.49, 14.60, 12.51, 14.72 | 12.77 |
| Python | 453.69, 403.12, 391.18, 405.41, 434.83, 415.18, 394.21 | 405.41 |

These timings compare two implementations on one input. Python uses a general CSV reader and stores all rows for later plotting. C++ uses a narrower numeric parser and retains only per-lap aggregates. The benchmark measures the batch tools, leaving browser rendering and network latency out of scope.

## Driver inputs and continuity

Both tools accept a UTF-8 byte order mark. Use ASCII decimal digits without underscore separators. The parity suite checks every output field.

- `longest_run_s` is the longest continuous duration within the lap. A gap over one second breaks the run.
- `braking_s`, `coasting_s` and `full_throttle_s` hold the earlier reading over each covered interval. Positive brake takes priority. With brake off, throttle at 0% counts as coasting and 100% counts as full throttle. Partial throttle is outside these three categories. The last sample has no implied duration.
- `up_transitions` and `down_transitions` count observed changes between positive gears on covered intervals. A jump from second to fourth counts as one upward transition. The samples cannot tell how many shifts occurred in between.

## Motion estimates

`braking_distance_m` sums the same trapezoidal distance only when the preceding brake reading is positive. This estimates travel with brake input, including any intervals where speed increases. It cannot measure stopping distance. The two synthetic laps both show 27.5 seconds under braking, yet cover about 1,415 m and 1,440 m during those intervals.

`min_accel_mps2` and `max_accel_mps2` are the smallest and largest signed changes in speed divided by elapsed seconds after converting km/h to m/s. They use intervals from 0.01 to 1 second inclusive. The lower bound limits amplification of timing noise. Both values are null when no such pair exists. These finite differences include sensor noise and do not measure lateral acceleration.
