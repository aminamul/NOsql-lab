
import os
import csv
import time
import random
import statistics
import json
import html
from pathlib import Path
from datetime import datetime, timezone, timedelta

import matplotlib.pyplot as plt
from pymongo import MongoClient
from pymongo.errors import PyMongoError


# ============================================================
# LABORATORY WORK №14
# NoSQL Monitoring Dashboard
# Variant 7: Delivery - courier_id
# ============================================================

# SETTINGS

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DATABASE_NAME = "lab14_monitoring"
COLLECTION_NAME = "events"

RECORDS_COUNT = 500
MEASUREMENTS_PER_RUN = 180
REPEATS = 3

INDEX_NAME = "idx_lab14_source_courier"

SLO_P95_MS = 200
SLO_ERROR_RATE = 1.0

OUTPUT_DIR = Path("lab14_results")
CHARTS_DIR = OUTPUT_DIR / "charts"

random.seed(14)


# ============================================================
# PREPARATION
# ============================================================

OUTPUT_DIR.mkdir(exist_ok=True)
CHARTS_DIR.mkdir(exist_ok=True)

all_metrics = []
summary = []
diagnostics = []

print("=" * 65)
print("LABORATORY WORK №14 - NOSQL MONITORING")
print("Variant 7: Delivery / Courier Events")
print("=" * 65)


# ============================================================
# CONNECT TO MONGODB
# ============================================================

try:
    client = MongoClient(
        MONGO_URI,
        serverSelectionTimeoutMS=5000
    )

    client.admin.command("ping")

    db = client[DATABASE_NAME]
    collection = db[COLLECTION_NAME]

    print("\n[OK] MongoDB connection established")
    print("[OK] Database:", DATABASE_NAME)
    print("[OK] Collection:", COLLECTION_NAME)

except Exception as error:
    print("\n[ERROR] Cannot connect to MongoDB!")
    print("Make sure MongoDB Community Server is running.")
    print("Error:", error)
    raise SystemExit(1)


# ============================================================
# CREATE SYNTHETIC COURIER DATA
# ============================================================

print("\n[1] Creating synthetic courier events...")

# Delete only records belonging to this laboratory.
collection.delete_many({"source": "lab14"})

courier_ids = list(range(1, 51))

events = []

event_types = [
    "order_received",
    "order_picked_up",
    "in_transit",
    "delivered",
    "delivery_failed"
]

for i in range(RECORDS_COUNT):
    events.append({
        "source": "lab14",
        "event_id": i + 1,
        "courier_id": random.choice(courier_ids),
        "order_id": 10000 + i,
        "event_type": random.choice(event_types),
        "status": "completed",
        "timestamp": datetime.now(timezone.utc)
    })

collection.insert_many(events)

print("[OK] Created records:", collection.count_documents(
    {"source": "lab14"}
))


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def percentile(values, q):
    """Calculate percentile using the laboratory method."""

    if not values:
        return 0

    values = sorted(values)

    index = int((len(values) - 1) * q + 0.5)
    index = max(0, min(index, len(values) - 1))

    return round(values[index], 3)


def calculate_metrics(rows, elapsed):
    """Calculate SLI metrics."""

    successful = [
        row for row in rows
        if row["success"] == 1
    ]

    errors = len(rows) - len(successful)

    latencies = [
        row["latency_ms"]
        for row in successful
    ]

    total = len(rows)

    error_rate = (
        errors / total * 100
        if total else 0
    )

    throughput = (
        len(successful) / elapsed
        if elapsed > 0 else 0
    )

    return {
        "requests": total,
        "successful": len(successful),
        "errors": errors,
        "error_rate": round(error_rate, 3),
        "throughput": round(throughput, 3),
        "p50": percentile(latencies, 0.50),
        "p95": percentile(latencies, 0.95),
        "p99": percentile(latencies, 0.99),
        "average": round(
            statistics.mean(latencies), 3
        ) if latencies else 0
    }


def save_csv(filename, rows, headers):
    with open(
        filename,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=headers
        )
        writer.writeheader()
        writer.writerows(rows)


# ============================================================
# EXPLAIN DIAGNOSTICS
# ============================================================

def get_explain(label):

    query = {
        "source": "lab14",
        "courier_id": 25
    }

    explain_result = collection.find(
        query
    ).explain("executionStats")

    stats = explain_result.get(
        "executionStats", {}
    )

    result = {
        "stage": "UNKNOWN",
        "totalDocsExamined": stats.get(
            "totalDocsExamined", 0
        ),
        "totalKeysExamined": stats.get(
            "totalKeysExamined", 0
        ),
        "executionTimeMillis": stats.get(
            "executionTimeMillis", 0
        )
    }

    def find_stage(node):
        if isinstance(node, dict):
            if "stage" in node:
                if node["stage"] in (
                    "IXSCAN", "COLLSCAN"
                ):
                    return node["stage"]

            for value in node.values():
                found = find_stage(value)
                if found:
                    return found

        elif isinstance(node, list):
            for value in node:
                found = find_stage(value)
                if found:
                    return found

        return None

    result["stage"] = find_stage(
        explain_result.get("queryPlanner", {})
    ) or "UNKNOWN"

    result["phase"] = label

    diagnostics.append(result)

    print("\nExplain:", label)
    print("Execution stage:", result["stage"])
    print(
        "Documents examined:",
        result["totalDocsExamined"]
    )
    print(
        "Index keys examined:",
        result["totalKeysExamined"]
    )
    print(
        "Execution time:",
        result["executionTimeMillis"],
        "ms"
    )

    return result


# ============================================================
# RUN MEASUREMENTS
# ============================================================

def run_measurements(phase, repetition):

    print(
        f"\nRunning {phase.upper()} "
        f"| repetition {repetition}/{REPEATS}"
    )

    # Warm-up requests are not included in measurements.
    for _ in range(10):
        collection.find_one({
            "source": "lab14",
            "courier_id": random.choice(courier_ids)
        })

    measurements = []

    start_run = time.perf_counter()

    for request_number in range(
        MEASUREMENTS_PER_RUN
    ):

        courier_id = random.choice(courier_ids)

        query = {
            "source": "lab14",
            "courier_id": courier_id
        }

        started = time.perf_counter()
        success = 1

        try:
            collection.find_one(query)

        except PyMongoError:
            success = 0

        elapsed_ms = (
            time.perf_counter() - started
        ) * 1000

        measurement = {
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "phase": phase,
            "repetition": repetition,
            "request_number": request_number + 1,
            "courier_id": courier_id,
            "latency_ms": round(elapsed_ms, 3),
            "success": success
        }

        measurements.append(measurement)
        all_metrics.append(measurement)

    total_elapsed = (
        time.perf_counter() - start_run
    )

    result = calculate_metrics(
        measurements,
        total_elapsed
    )

    result["phase"] = phase
    result["repetition"] = repetition
    result["elapsed_seconds"] = round(
        total_elapsed, 3
    )

    summary.append(result)

    print("Requests:", result["requests"])
    print("Errors:", result["errors"])
    print("Average latency:", result["average"], "ms")
    print("P50:", result["p50"], "ms")
    print("P95:", result["p95"], "ms")
    print("P99:", result["p99"], "ms")
    print("Error rate:", result["error_rate"], "%")
    print("Throughput:", result["throughput"], "ops/sec")

    return result


# ============================================================
# PHASE 1: WITHOUT INDEX
# ============================================================

print("\n" + "=" * 65)
print("PHASE 1: MEASUREMENTS WITHOUT INDEX")
print("=" * 65)

# Remove only the index created by this script.
existing_indexes = [
    index["name"]
    for index in collection.list_indexes()
]

if INDEX_NAME in existing_indexes:
    collection.drop_index(INDEX_NAME)

explain_before = get_explain("WITHOUT INDEX")

for repetition in range(1, REPEATS + 1):
    run_measurements(
        "without_index",
        repetition
    )


# ============================================================
# PHASE 2: CREATE INDEX
# ============================================================

print("\n" + "=" * 65)
print("PHASE 2: CREATING INDEX")
print("=" * 65)

collection.create_index(
    [
        ("source", 1),
        ("courier_id", 1)
    ],
    name=INDEX_NAME
)

print("[OK] Index created:", INDEX_NAME)

explain_after = get_explain("WITH INDEX")


# ============================================================
# PHASE 3: MEASUREMENTS WITH INDEX
# ============================================================

print("\n" + "=" * 65)
print("PHASE 3: MEASUREMENTS WITH INDEX")
print("=" * 65)

for repetition in range(1, REPEATS + 1):
    run_measurements(
        "with_index",
        repetition
    )


# ============================================================
# SAVE METRICS TO CSV
# ============================================================

print("\n[4] Saving CSV files...")

save_csv(
    OUTPUT_DIR / "metrics.csv",
    all_metrics,
    [
        "timestamp",
        "phase",
        "repetition",
        "request_number",
        "courier_id",
        "latency_ms",
        "success"
    ]
)

save_csv(
    OUTPUT_DIR / "summary.csv",
    summary,
    [
        "phase",
        "repetition",
        "requests",
        "successful",
        "errors",
        "error_rate",
        "throughput",
        "average",
        "p50",
        "p95",
        "p99",
        "elapsed_seconds"
    ]
)

save_csv(
    OUTPUT_DIR / "explain.csv",
    diagnostics,
    [
        "phase",
        "stage",
        "totalDocsExamined",
        "totalKeysExamined",
        "executionTimeMillis"
    ]
)

print("[OK] metrics.csv")
print("[OK] summary.csv")
print("[OK] explain.csv")


# ============================================================
# OVERALL METRICS
# ============================================================

overall_elapsed = sum(
    row["elapsed_seconds"]
    for row in summary
)

overall = calculate_metrics(
    all_metrics,
    overall_elapsed
)

print("\n" + "=" * 65)
print("OVERALL MONITORING RESULTS")
print("=" * 65)

for key, value in overall.items():
    print(f"{key}: {value}")


# ============================================================
# COMPARE BEFORE AND AFTER INDEX
# ============================================================

def average_phase(phase, field):

    values = [
        row[field]
        for row in summary
        if row["phase"] == phase
    ]

    return (
        statistics.mean(values)
        if values else 0
    )


before_p95 = average_phase(
    "without_index", "p95"
)

after_p95 = average_phase(
    "with_index", "p95"
)

before_throughput = average_phase(
    "without_index", "throughput"
)

after_throughput = average_phase(
    "with_index", "throughput"
)

print("\n" + "=" * 65)
print("INDEX PERFORMANCE COMPARISON")
print("=" * 65)

print("P95 without index:", round(before_p95, 3), "ms")
print("P95 with index:", round(after_p95, 3), "ms")

print(
    "Throughput without index:",
    round(before_throughput, 3),
    "ops/sec"
)

print(
    "Throughput with index:",
    round(after_throughput, 3),
    "ops/sec"
)

if before_p95 > 0:
    improvement = (
        (before_p95 - after_p95)
        / before_p95 * 100
    )

    print(
        "P95 change:",
        round(improvement, 2),
        "%"
    )


# ============================================================
# ALERTS AND SLO
# ============================================================

print("\n" + "=" * 65)
print("SLO AND ALERT CHECK")
print("=" * 65)

print(
    f"SLO: P95 <= {SLO_P95_MS} ms "
    f"and Error Rate < {SLO_ERROR_RATE}%"
)

print("Overall P95:", overall["p95"], "ms")
print("Overall error rate:", overall["error_rate"], "%")

if overall["p95"] > SLO_P95_MS:
    print("[ALERT] P95 is above the configured threshold!")
else:
    print("[OK] P95 is within the configured threshold.")

if overall["error_rate"] > SLO_ERROR_RATE:
    print("[ALERT] Error rate is above 1%!")
else:
    print("[OK] Error rate is within the configured threshold.")

# Check actual five-minute window.
timestamps = [
    datetime.fromisoformat(row["timestamp"])
    for row in all_metrics
]

if timestamps:
    last_time = max(timestamps)
    window_start = last_time - timedelta(minutes=5)

    last_five_minutes = [
        row for row in all_metrics
        if datetime.fromisoformat(
            row["timestamp"]
        ) >= window_start
    ]

    window_elapsed = (
        max(timestamps) - min(timestamps)
    ).total_seconds()

    if window_elapsed >= 300:
        window_result = calculate_metrics(
            last_five_minutes,
            300
        )

        print("\nFive-minute alert evaluation:")
        print("P95:", window_result["p95"], "ms")
        print("Error rate:", window_result["error_rate"], "%")

        if window_result["p95"] > SLO_P95_MS:
            print("[ALERT] P95 exceeded for the five-minute window.")

        if window_result["error_rate"] > SLO_ERROR_RATE:
            print("[ALERT] Error rate exceeded for the five-minute window.")

    else:
        print(
            "\n[INFO] Less than five minutes of observations."
        )
        print(
            "Five-minute alert persistence cannot be verified "
            "in this short experiment."
        )


# ============================================================
# MONGODB SERVER DIAGNOSTICS
# ============================================================

print("\n" + "=" * 65)
print("MONGODB SERVER DIAGNOSTICS")
print("=" * 65)

try:
    server_status = db.command("serverStatus")

    connections = server_status.get(
        "connections", {}
    )

    opcounters = server_status.get(
        "opcounters", {}
    )

    diagnostic_text = []

    diagnostic_text.append(
        "MongoDB serverStatus diagnostics"
    )

    diagnostic_text.append(
        "\nConnections:"
    )

    diagnostic_text.append(
        json.dumps(
            connections,
            indent=4,
            default=str
        )
    )

    diagnostic_text.append(
        "\nOperation counters:"
    )

    diagnostic_text.append(
        json.dumps(
            opcounters,
            indent=4,
            default=str
        )
    )

    diagnostic_text.append(
        "\nMemory:"
    )

    diagnostic_text.append(
        json.dumps(
            server_status.get("mem", {}),
            indent=4,
            default=str
        )
    )

    diagnostic_output = "\n".join(
        diagnostic_text
    )

    print(diagnostic_output)

    with open(
        OUTPUT_DIR / "server_diagnostics.txt",
        "w",
        encoding="utf-8"
    ) as file:
        file.write(diagnostic_output)

except PyMongoError as error:
    print(
        "[WARNING] serverStatus is unavailable:",
        error
    )

    with open(
        OUTPUT_DIR / "server_diagnostics.txt",
        "w",
        encoding="utf-8"
    ) as file:
        file.write(str(error))


# ============================================================
# CHART 1: LATENCY OVER TIME
# ============================================================

print("\n[5] Building dashboard charts...")

latencies = [
    row["latency_ms"]
    for row in all_metrics
    if row["success"] == 1
]

plt.figure(figsize=(11, 5))

plt.plot(
    range(1, len(latencies) + 1),
    latencies
)

plt.xlabel("Request number")
plt.ylabel("Latency (ms)")
plt.title("Courier Events - Latency Over Time")
plt.grid(True)

plt.tight_layout()

plt.savefig(
    CHARTS_DIR / "latency.png",
    dpi=160
)

plt.close()


# ============================================================
# CHART 2: LATENCY DISTRIBUTION
# ============================================================

plt.figure(figsize=(9, 5))

if latencies:
    plt.hist(
        latencies,
        bins=20,
        edgecolor="black"
    )

plt.xlabel("Latency (ms)")
plt.ylabel("Number of requests")
plt.title("Distribution of Request Latency")
plt.grid(True)

plt.tight_layout()

plt.savefig(
    CHARTS_DIR / "histogram.png",
    dpi=160
)

plt.close()


# ============================================================
# CHART 3: SUCCESS AND ERRORS
# ============================================================

success_count = sum(
    row["success"] == 1
    for row in all_metrics
)

error_count = sum(
    row["success"] == 0
    for row in all_metrics
)

plt.figure(figsize=(7, 5))

plt.bar(
    ["Successful", "Errors"],
    [success_count, error_count]
)

plt.ylabel("Number of requests")
plt.title("Successful Requests vs Errors")

plt.tight_layout()

plt.savefig(
    CHARTS_DIR / "results.png",
    dpi=160
)

plt.close()

print("[OK] Three charts created.")


# ============================================================
# GENERATE HTML DASHBOARD
# ============================================================

print("\n[6] Generating HTML dashboard...")

def make_table(rows):

    output = ""

    for row in rows:
        output += "<tr>"

        for value in row:
            output += (
                "<td>" +
                html.escape(str(value)) +
                "</td>"
            )

        output += "</tr>"

    return output


table_rows = []

for row in summary:
    table_rows.append([
        row["phase"],
        row["repetition"],
        row["requests"],
        row["errors"],
        row["error_rate"],
        row["throughput"],
        row["p50"],
        row["p95"],
        row["p99"]
    ])

dashboard_html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>MongoDB Monitoring Dashboard</title>

<style>
body {{
    font-family: Arial, sans-serif;
    background: #f3f5f7;
    margin: 30px;
    color: #222;
}}

h1, h2 {{
    color: #243b53;
}}

.cards {{
    display: flex;
    flex-wrap: wrap;
    gap: 15px;
}}

.card {{
    background: white;
    padding: 20px;
    border-radius: 8px;
    min-width: 150px;
    box-shadow: 0 2px 5px #ccc;
}}

.value {{
    font-size: 25px;
    font-weight: bold;
}}

table {{
    border-collapse: collapse;
    width: 100%;
    background: white;
}}

th, td {{
    border: 1px solid #ddd;
    padding: 10px;
    text-align: center;
}}

th {{
    background: #dce6f1;
}}

img {{
    max-width: 100%;
    background: white;
    margin-bottom: 20px;
    border-radius: 8px;
}}

.section {{
    background: white;
    padding: 20px;
    margin-top: 20px;
    border-radius: 8px;
}}
</style>
</head>

<body>

<h1>MongoDB Monitoring Dashboard</h1>

<p>Laboratory Work №14 | Variant 7: Delivery</p>

<div class="cards">

<div class="card">
Latency P95
<div class="value">{overall["p95"]} ms</div>
</div>

<div class="card">
Latency P50
<div class="value">{overall["p50"]} ms</div>
</div>

<div class="card">
Latency P99
<div class="value">{overall["p99"]} ms</div>
</div>

<div class="card">
Error Rate
<div class="value">{overall["error_rate"]}%</div>
</div>

<div class="card">
Throughput
<div class="value">{overall["throughput"]}</div>
<small>ops/sec</small>
</div>

<div class="card">
Total Requests
<div class="value">{overall["requests"]}</div>
</div>

</div>

<div class="section">
<h2>Performance Comparison</h2>

<p>P95 without index: {round(before_p95, 3)} ms</p>
<p>P95 with index: {round(after_p95, 3)} ms</p>

<p>Throughput without index:
{round(before_throughput, 3)} ops/sec</p>

<p>Throughput with index:
{round(after_throughput, 3)} ops/sec</p>
</div>

<div class="section">
<h2>Latency Over Time</h2>
<img src="charts/latency.png">
</div>

<div class="section">
<h2>Latency Distribution</h2>
<img src="charts/histogram.png">
</div>

<div class="section">
<h2>Successful Requests and Errors</h2>
<img src="charts/results.png">
</div>

<div class="section">
<h2>Detailed Measurement Results</h2>

<table>
<tr>
<th>Phase</th>
<th>Repeat</th>
<th>Requests</th>
<th>Errors</th>
<th>Error Rate %</th>
<th>Throughput</th>
<th>P50 ms</th>
<th>P95 ms</th>
<th>P99 ms</th>
</tr>

{make_table(table_rows)}

</table>
</div>

<div class="section">
<h2>SLO Configuration</h2>
<p>Target P95: <= {SLO_P95_MS} ms</p>
<p>Target Error Rate: < {SLO_ERROR_RATE}%</p>
<p>Observed P95: {overall["p95"]} ms</p>
<p>Observed Error Rate: {overall["error_rate"]}%</p>
</div>

</body>
</html>
"""

with open(
    OUTPUT_DIR / "dashboard.html",
    "w",
    encoding="utf-8"
) as file:
    file.write(dashboard_html)


# ============================================================
# FINAL RESULTS
# ============================================================

print("\n" + "=" * 65)
print("LABORATORY WORK COMPLETED SUCCESSFULLY")
print("=" * 65)

print("\nGenerated files:")

for path in sorted(OUTPUT_DIR.rglob("*")):
    if path.is_file():
        print(" -", path)

print("\nOpen this file in your browser:")
print(OUTPUT_DIR / "dashboard.html")

print("\nAll measurements are based on actual MongoDB requests.")
print("No artificial performance values were generated.")

client.close()

print("\nMongoDB connection closed.")
print("DONE!")
