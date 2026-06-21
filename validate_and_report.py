"""
Sensor Data Quality Pipeline - Validation & Outputs
--------------------------------------------------------
1. Data quality checks (null %, range constraints, duplicate detection,
   simple distribution drift check) - run against the RAW layer, since
   that's where you want to catch problems before they become invisible.
2. SQL query: top anomalous sensors
3. Visualization: anomaly rate over time

Run:
    python validate_and_report.py
"""

import sqlite3
import pandas as pd
import matplotlib.pyplot as plt

DB_PATH = "sensor_data.db"


def run_validation_checks(conn):
    raw = pd.read_sql("SELECT * FROM raw_sensor_readings", conn)

    print("=== Data Quality Checks (raw layer) ===")

    # 1. Null percentage per column
    null_pct = (raw.isna().mean() * 100).round(2)
    print("\nNull % by column:")
    for col, pct in null_pct.items():
        if pct > 0:
            print(f"  {col}: {pct}%")

    # 2. Range constraints: noise_level should never be negative in reality
    invalid_noise = (raw["noise_level"] < 0).sum()
    print(f"\nRange check: {invalid_noise} rows with impossible noise_level (< 0)")

    # 3. Duplicate row detection
    n_dupes = raw.duplicated().sum()
    print(f"Duplicate check: {n_dupes} exact duplicate rows found")

    # 4. Simple distribution drift check: compare first-half vs second-half
    # mean amplitude per sensor. A large shift could mean sensor drift or
    # a calibration problem, worth flagging even with a naive check like this.
    raw_sorted = raw.dropna(subset=["amplitude"]).copy()
    raw_sorted["timestamp"] = pd.to_datetime(raw_sorted["timestamp"])
    raw_sorted = raw_sorted.sort_values("timestamp")
    midpoint = len(raw_sorted) // 2
    first_half_avg = raw_sorted.iloc[:midpoint].groupby("sensor_id")["amplitude"].mean()
    second_half_avg = raw_sorted.iloc[midpoint:].groupby("sensor_id")["amplitude"].mean()
    drift = (second_half_avg - first_half_avg).round(3)
    print("\nDistribution drift check (2nd half avg - 1st half avg amplitude, per sensor):")
    for sensor, d in drift.items():
        flag = "  <-- check this" if abs(d) > 0.3 else ""
        print(f"  {sensor}: {d:+.3f}{flag}")


def top_anomalous_sensors_query(conn):
    query = """
        SELECT
            sensor_id,
            SUM(n_anomalies) AS total_anomalies,
            SUM(n_readings) AS total_readings,
            ROUND(100.0 * SUM(n_anomalies) / SUM(n_readings), 2) AS overall_anomaly_rate_pct
        FROM analytics_sensor_hourly
        GROUP BY sensor_id
        ORDER BY overall_anomaly_rate_pct DESC
    """
    print("\n=== Top Anomalous Sensors (SQL query against analytics layer) ===")
    df = pd.read_sql(query, conn)
    print(df.to_string(index=False))
    return df


def plot_anomaly_rate_over_time(conn):
    df = pd.read_sql("SELECT * FROM analytics_sensor_hourly", conn)
    df["hour"] = pd.to_datetime(df["hour"])

    hourly_overall = (
        df.groupby("hour")
        .apply(lambda g: 100 * g["n_anomalies"].sum() / g["n_readings"].sum(), include_groups=False)
        .reset_index(name="anomaly_rate_pct")
    )

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(hourly_overall["hour"], hourly_overall["anomaly_rate_pct"],
            marker="o", color="#d1242f")
    ax.set_xlabel("Hour")
    ax.set_ylabel("Anomaly rate (%)")
    ax.set_title("Sensor Anomaly Rate Over Time (all sensors combined)")
    fig.autofmt_xdate()
    plt.tight_layout()
    plt.savefig("anomaly_rate_plot.png", dpi=150)
    print("\nSaved anomaly_rate_plot.png")


if __name__ == "__main__":
    conn = sqlite3.connect(DB_PATH)
    run_validation_checks(conn)
    top_anomalous_sensors_query(conn)
    plot_anomaly_rate_over_time(conn)
    conn.close()
