import csv
from dataclasses import replace
from statistics import mean, stdev

from sim import Params, Shelter


SEEDS = 30
T_95_DF29 = 2.0452
METRICS = (
    "turned_away_pct",
    "avg_wait_h",
    "urgent_wait_h",
    "missed_meals_per_day",
    "adoptions_per_day",
    "occupancy_pct",
    "doctor_load_pct",
    "staff_load_pct",
)


def run_one(params, seed):
    return Shelter(params, seed=seed).run().results()


def summarize(params, seeds=SEEDS):
    runs = [run_one(params, seed) for seed in range(seeds)]
    summary = {}
    for metric in METRICS:
        values = [run[metric] for run in runs]
        average = mean(values)
        margin = T_95_DF29 * stdev(values) / (seeds ** 0.5) if seeds > 1 else 0.0
        summary[metric] = (average, average - margin, average + margin)
    return summary


def write_csv(filename, rows):
    columns = (
        "experiment",
        "rescue_reports_per_day",
        "doctors",
        "staff",
        "capacity",
        "seed_count",
        "metric",
        "mean",
        "ci95_low",
        "ci95_high",
    )
    with open(filename, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def print_summary(title, rows):
    print(title)
    print(
        f"{'Doctors':>7} {'Staff':>5} {'Capacity':>8} "
        f"{'Metric':>24} {'Mean':>12} {'95% CI':>24}"
    )
    for row in rows:
        print(
            f"{row['doctors']:>7} {row['staff']:>5} {row['capacity']:>8} "
            f"{row['metric']:>24} {row['mean']:>12.2f} "
            f"[{row['ci95_low']:>9.2f}, {row['ci95_high']:>9.2f}]"
        )


def main():
    csv_rows = []

    baseline = Params()
    doctors_rows = []
    print(f"Doctors 1-5 experiment ({SEEDS} seeds, 8 rescue reports/day)")
    print(
        f"{'Doctors':>7} {'Staff':>5} {'Capacity':>8} "
        f"{'Metric':>24} {'Mean':>12} {'95% CI':>24}"
    )
    for doctors in range(1, 6):
        params = replace(baseline, doctors=doctors)
        summary = summarize(params)
        for metric, (average, low, high) in summary.items():
            row = {
                "experiment": "doctors_1_5",
                "rescue_reports_per_day": params.arrivals_per_day,
                "doctors": params.doctors,
                "staff": params.staff,
                "capacity": params.capacity,
                "seed_count": SEEDS,
                "metric": metric,
                "mean": round(average, 6),
                "ci95_low": round(low, 6),
                "ci95_high": round(high, 6),
            }
            csv_rows.append(row)
            doctors_rows.append(row)
            print(
                f"{params.doctors:>7} {params.staff:>5} {params.capacity:>8} "
                f"{metric:>24} {average:>12.2f} [{low:>9.2f}, {high:>9.2f}]"
            )

    demand_rows = []
    for rescue_reports in (4, 8, 12):
        print(f"\nDoctors 1-5 at {rescue_reports} rescue reports/day ({SEEDS} seeds)")
        print(
            f"{'Doctors':>7} {'Staff':>5} {'Capacity':>8} "
            f"{'Metric':>24} {'Mean':>12} {'95% CI':>24}"
        )
        for doctors in range(1, 6):
            params = replace(baseline, doctors=doctors, arrivals_per_day=rescue_reports)
            summary = summarize(params)
            for metric, (average, low, high) in summary.items():
                row = {
                    "experiment": "doctors_by_demand",
                    "rescue_reports_per_day": rescue_reports,
                    "doctors": params.doctors,
                    "staff": params.staff,
                    "capacity": params.capacity,
                    "seed_count": SEEDS,
                    "metric": metric,
                    "mean": round(average, 6),
                    "ci95_low": round(low, 6),
                    "ci95_high": round(high, 6),
                }
                csv_rows.append(row)
                demand_rows.append(row)
                print(
                    f"{params.doctors:>7} {params.staff:>5} {params.capacity:>8} "
                    f"{metric:>24} {average:>12.2f} [{low:>9.2f}, {high:>9.2f}]"
                )

    best_params = replace(baseline, doctors=3, staff=3, capacity=80)
    best_summary = summarize(best_params)
    print(
        f"\nRecheck setup: 3 doctors, 3 staff, 80 kennels "
        f"({SEEDS} seeds, {baseline.arrivals_per_day:.0f} rescue reports/day)"
    )
    print(
        f"{'Doctors':>7} {'Staff':>5} {'Capacity':>8} "
        f"{'Metric':>24} {'Mean':>12} {'95% CI':>24}"
    )
    for metric, (average, low, high) in best_summary.items():
        row = {
            "experiment": "best_setup_recheck",
            "rescue_reports_per_day": best_params.arrivals_per_day,
            "doctors": best_params.doctors,
            "staff": best_params.staff,
            "capacity": best_params.capacity,
            "seed_count": SEEDS,
            "metric": metric,
            "mean": round(average, 6),
            "ci95_low": round(low, 6),
            "ci95_high": round(high, 6),
        }
        csv_rows.append(row)
        print(
            f"{best_params.doctors:>7} {best_params.staff:>5} "
            f"{best_params.capacity:>8} {metric:>24} {average:>12.2f} "
            f"[{low:>9.2f}, {high:>9.2f}]"
        )

    write_csv("experiments_extra.csv", csv_rows)
    print(f"\nCSV saved: experiments_extra.csv ({len(csv_rows)} metric rows)")


if __name__ == "__main__":
    main()
