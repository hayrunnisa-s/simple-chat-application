
import csv
from pathlib import Path

import matplotlib.pyplot as plt


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SUMMARY_FILE = (
    PROJECT_ROOT / "docs" / "test-evidence"
    / "benchmark_summary.csv"
)

OUTPUT_FOLDER = (
    PROJECT_ROOT / "docs" / "test-evidence"
)

OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)


def parse_number(value):
    """Convert numbers using either comma or dot decimals."""
    return float(value.strip().replace(",", "."))


with SUMMARY_FILE.open(
    "r",
    encoding="utf-8-sig",
    newline="",
) as file:
    data = list(csv.DictReader(file))


runs = [int(row["Run"]) for row in data]

latencies = [
    parse_number(row["Average_Latency_ms"])
    for row in data
]

throughputs = [
    parse_number(row["Throughput_Deliveries_Per_Second"])
    for row in data
]

success_rates = [
    parse_number(row["Success_Rate_Percent"])
    for row in data
]


# Graph 1: Average latency
plt.figure(figsize=(8, 5))
plt.plot(runs, latencies, marker="o")
plt.title("Average Message Latency by Test Run")
plt.xlabel("Test Run")
plt.ylabel("Average Latency (ms)")
plt.xticks(runs)
plt.grid(True)
plt.tight_layout()

plt.savefig(
    OUTPUT_FOLDER / "benchmark_latency.png",
    dpi=300,
)
plt.close()


# Graph 2: Throughput
plt.figure(figsize=(8, 5))
plt.bar(runs, throughputs)
plt.title("Message Delivery Throughput by Test Run")
plt.xlabel("Test Run")
plt.ylabel("Deliveries per Second")
plt.xticks(runs)
plt.grid(axis="y")
plt.tight_layout()

plt.savefig(
    OUTPUT_FOLDER / "benchmark_throughput.png",
    dpi=300,
)
plt.close()


# Graph 3: Delivery success rate
plt.figure(figsize=(8, 5))
plt.bar(runs, success_rates)
plt.title("Delivery Success Rate by Test Run")
plt.xlabel("Test Run")
plt.ylabel("Success Rate (%)")
plt.xticks(runs)
plt.ylim(0, 110)
plt.grid(axis="y")
plt.tight_layout()

plt.savefig(
    OUTPUT_FOLDER / "benchmark_success_rate.png",
    dpi=300,
)
plt.close()


print("All benchmark graphs created successfully.")
print("Output folder:", OUTPUT_FOLDER)

print("Created files:")
print("- benchmark_latency.png")
print("- benchmark_throughput.png")
print("- benchmark_success_rate.png")
