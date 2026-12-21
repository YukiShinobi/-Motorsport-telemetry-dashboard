// C++17 batch reader for the six numeric columns exported by the replay server.
#include <algorithm>
#include <array>
#include <charconv>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

using namespace std::literals;
constexpr auto header = "lap,elapsed_s,speed_kph,throttle_pct,brake_pct,gear"sv;
constexpr double max_interval_s = 1.0;

double number(std::string_view token) {
    if (token.size() >= 2 && token.front() == '"' && token.back() == '"') {
        token.remove_prefix(1);
        token.remove_suffix(1);
    }
    while (!token.empty() && (token.front() == ' ' || token.front() == '\t')) token.remove_prefix(1);
    while (!token.empty() && (token.back() == ' ' || token.back() == '\t')) token.remove_suffix(1);
    if (token.size() > 1 && token.front() == '+' && token[1] != '-') token.remove_prefix(1);
    double x{};
    auto result = std::from_chars(token.data(), token.data() + token.size(), x);
    if (result.ec != std::errc{} || result.ptr != token.data() + token.size() || !std::isfinite(x))
        throw std::runtime_error("expected a finite number");
    return x;
}

struct Sample {
    int lap;
    double time, speed, throttle, brake;
    int gear;
};

Sample parse(std::string_view row) {
    std::array<double, 6> fields{};
    for (std::size_t i = 0; i < fields.size(); ++i) {
        const auto comma = row.find(',');
        if ((comma == row.npos) != (i == fields.size() - 1))
            throw std::runtime_error("expected six columns");
        fields[i] = number(row.substr(0, comma));
        if (comma != row.npos) row.remove_prefix(comma + 1);
    }
    const auto [lap, time, speed, throttle, brake, gear] = fields;
    if (lap < 1 || lap > 1'000'000 || std::trunc(lap) != lap) throw std::runtime_error("invalid lap");
    if (time < 0 || time > 1e9) throw std::runtime_error("invalid time");
    if (speed < 0 || speed > 2'000) throw std::runtime_error("invalid speed");
    if (throttle < 0 || throttle > 100 || brake < 0 || brake > 100)
        throw std::runtime_error("invalid pedal reading");
    if (gear < 0 || gear > 8 || std::trunc(gear) != gear) throw std::runtime_error("invalid gear");
    return {static_cast<int>(lap), time, speed, throttle, brake, static_cast<int>(gear)};
}

struct Lap {
    int id;
    std::uint64_t count = 0, gaps = 0;
    double first, last, low, high;
    double sum = 0, distance_m = 0, covered_s = 0;

    double braking_distance = 0, min_accel = 0, max_accel = 0;
    bool have_accel = false;
    Sample previous{};
    double run = 0, longest = 0, braking = 0, coasting = 0, full = 0;
    std::uint64_t up = 0, down = 0;

    explicit Lap(Sample s) : id(s.lap), first(s.time), last(s.time), low(s.speed), high(s.speed) {}

    void add(Sample s) {
        // Integrate only observed, closely spaced pairs within this lap.
        if (count > 0) {
            const double dt = s.time - last;
            if (dt <= max_interval_s) {
                covered_s += dt;
                run += dt;
                longest = std::max(longest, run);
                const double metres = (previous.speed + s.speed) * 0.5 * dt / 3.6;
                distance_m += metres;
                if (dt >= 0.01) {
                    const double accel = (s.speed - previous.speed) / 3.6 / dt;
                    min_accel = have_accel ? std::min(min_accel, accel) : accel;
                    max_accel = have_accel ? std::max(max_accel, accel) : accel;
                    have_accel = true;
                }
                if (previous.brake > 0) {
                    braking += dt;
                    braking_distance += metres;
                }
                else if (previous.throttle == 0) coasting += dt;
                else if (previous.throttle == 100) full += dt;
                if (previous.gear && s.gear) {
                    up += s.gear > previous.gear;
                    down += s.gear < previous.gear;
                }
            } else {
                run = 0;
                ++gaps;
            }
        }
        last = s.time;
        previous = s;
        low = std::min(low, s.speed);
        high = std::max(high, s.speed);
        sum += s.speed;
        ++count;
    }

    void write(std::ostream& out) const {
        out << R"({"lap":)" << id << R"(,"samples":)" << count
            << R"(,"sample_span_s":)" << last - first
            << R"(,"min_speed_kph":)" << low << R"(,"max_speed_kph":)" << high
            << R"(,"sample_mean_speed_kph":)" << sum / count
            << R"(,"covered_s":)" << covered_s << R"(,"excluded_gaps":)" << gaps
            << R"(,"estimated_distance_m":)" << distance_m
            << R"(,"braking_distance_m":)" << braking_distance
            << R"(,"min_accel_mps2":)";
        if (have_accel) out << min_accel;
        else out << "null";
        out << R"(,"max_accel_mps2":)";
        if (have_accel) out << max_accel;
        else out << "null";
        out << R"(,"longest_run_s":)" << longest
            << R"(,"braking_s":)" << braking << R"(,"coasting_s":)" << coasting
            << R"(,"full_throttle_s":)" << full
            << R"(,"up_transitions":)" << up << R"(,"down_transitions":)" << down
            << R"(,"time_mean_speed_kph":)";
        if (covered_s > 0) out << distance_m * 3.6 / covered_s;
        else out << "null";
        out << '}';
    }
};

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: telemetry FILE.csv\n";
        return 2;
    }
    std::ifstream input(argv[1]);
    if (!input) {
        std::cerr << "Cannot open input file\n";
        return 2;
    }
    std::vector<Lap> laps;
    std::string line;
    std::uint64_t row = 0;
    try {
        while (std::getline(input, line)) {
            ++row;
            if (!line.empty() && line.back() == '\r') line.pop_back();
            if (row == 1) {
                if (line.compare(0, 3, "\xEF\xBB\xBF") == 0) line.erase(0, 3);
                if (line != header) throw std::runtime_error("unexpected header");
                continue;
            }
            if (line.empty()) continue;
            const auto s = parse(line);
            if (!laps.empty() && (s.time <= laps.back().last || s.lap < laps.back().id))
                throw std::runtime_error("time must increase and laps cannot go backwards");
            if (laps.empty() || s.lap != laps.back().id) laps.emplace_back(s);
            laps.back().add(s);
        }
        if (input.bad()) throw std::runtime_error("file read failed");
        if (laps.empty()) throw std::runtime_error("no data");
    } catch (const std::runtime_error& err) {
        std::cerr << "Line " << row << ": " << err.what() << '\n';
        return 1;
    }
    // Validate the entire session before returning anything to downstream tools.
    std::cout << std::setprecision(17) << '[';
    for (std::size_t i = 0; i < laps.size(); ++i) {
        if (i) std::cout << ',';
        laps[i].write(std::cout);
    }
    std::cout << "]\n";
}
