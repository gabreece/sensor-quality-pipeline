"""
Sensor Data Quality Pipeline - Transform & Load
---------------------------------------------------
Three-layer pipeline against a SQLite database:

  1. Raw layer       - load the CSV exactly as received, no cleaning
  2. Staging layer    - remove nulls, filter impossible values, add
                         calculated columns (SNR, rolling average)
  3. Analytics layer  - aggregate by sensor + hour, compute anomaly rates

Run:
    python pipeline.py
"""

import sqlite3
import pandas as pd
import numpy as np

DB_PATH = "sensor_data.db"
RAW_CSV = "raw_sensor_data.csv"


def load_raw_layer(conn):
    """Load the CSV exactly as-is into a raw table. No cleaning here on
    purpose, the raw layer should always reflect exactly what the source
    sent, so you can always re-derive staging/analytics if your cleaning
    logic changes later."""
    df = pd.read_csv(RAW_CSV)
    df.to_sql("raw_sensor_readings", conn, if_exists="replace", index=False)
    print(f"Raw layer: loaded {len(df)} rows as-is (including nulls, duplicates, bad values)")
    return df


def build_staging_layer(conn, raw_df):
    """
    Clean the raw data:
      - drop exact duplicate rows
      - drop rows with null amplitude or frequency (can't analyze without them)
      - filter out physically impossible noise_level readings (sentinel: -999)
      - standardize timestamp to a proper datetime type
      - add calculated columns: SNR (signal-to-noise ratio) and a
        3-reading rolling average amplitude per sensor
    """
    df = raw_df.copy()

    before = len(df)
    df = df.drop_duplicates()
    n_dupes = before - len(df)

    before = len(df)
    df = df.dropna(subset=["amplitude", "frequency"])
    n_nulls = before - len(df)

    before = len(df)
    df = df[df["noise_level"] > 0]  # -999 sentinel and any other impossible negative reading
    n_invalid = before - len(df)

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values(["sensor_id", "timestamp"]).reset_index(drop=True)

    # Calculated column: signal-to-noise ratio
    df["snr"] = round(df["amplitude"] / df["noise_level"], 3)

    # Calculated column: 3-reading rolling average amplitude, per sensor
    df["amplitude_rolling_avg"] = (
        df.groupby("sensor_id")["amplitude"]
        .transform(lambda s: s.rolling(window=3, min_periods=1).mean())
        .round(3)
    )

    df.to_sql("staging_sensor_readings", conn, if_exists="replace", index=False)

    print(f"Staging layer: dropped {n_dupes} duplicate rows, {n_nulls} rows with missing "
          f"amplitude/frequency, {n_invalid} rows with invalid noise_level (e.g. -999 sentinel)")
    print(f"Staging layer: {len(df)} clean rows remain, added snr + amplitude_rolling_avg columns")
    return df


def build_analytics_layer(conn, staging_df):
    """
    Aggregate to hourly, per-sensor summary stats and anomaly rates.
    This is the table a dashboard or downstream report would actually query.
    """
    df = staging_df.copy()
    df["hour"] = df["timestamp"].dt.floor("h")

    summary = (
        df.groupby(["sensor_id", "hour"])
        .agg(
            n_readings=("amplitude", "count"),
            avg_amplitude=("amplitude", "mean"),
            avg_snr=("snr", "mean"),
            n_anomalies=("anomaly_flag", "sum"),
        )
        .reset_index()
    )
    summary["anomaly_rate_pct"] = round(100 * summary["n_anomalies"] / summary["n_readings"], 2)
    summary["avg_amplitude"] = summary["avg_amplitude"].round(3)
    summary["avg_snr"] = summary["avg_snr"].round(3)

    summary.to_sql("analytics_sensor_hourly", conn, if_exists="replace", index=False)
    print(f"Analytics layer: built hourly summary, {len(summary)} sensor-hour rows")
    return summary


def main():
    conn = sqlite3.connect(DB_PATH)

    raw_df = load_raw_layer(conn)
    staging_df = build_staging_layer(conn, raw_df)
    build_analytics_layer(conn, staging_df)

    conn.commit()
    conn.close()
    print(f"\nDone. All three layers saved to {DB_PATH}: "
          f"raw_sensor_readings, staging_sensor_readings, analytics_sensor_hourly")


if __name__ == "__main__":
    main()
