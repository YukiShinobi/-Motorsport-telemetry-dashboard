"""Quality-aware lap summary comparison, independent of chart rendering."""


def compare(left, right):
    """Compare two summary rows and expose coverage caveats."""
    required = ("lap", "sample_mean_speed_kph", "time_mean_speed_kph", "covered_s", "excluded_gaps")
    if any(not isinstance(row, dict) or any(key not in row for key in required) for row in (left, right)):
        raise ValueError("summary rows are incomplete")
    return {"left_lap": left["lap"], "right_lap": right["lap"],
            "sample_mean_delta_kph": left["sample_mean_speed_kph"] - right["sample_mean_speed_kph"],
            "time_mean_delta_kph": None if left["time_mean_speed_kph"] is None or right["time_mean_speed_kph"] is None
            else left["time_mean_speed_kph"] - right["time_mean_speed_kph"],
            "coverage_warning": bool(left["excluded_gaps"] or right["excluded_gaps"]),
            "covered_s": {"left": left["covered_s"], "right": right["covered_s"]}}
