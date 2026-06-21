# Sensor Data Quality Pipeline

A small ETL-style pipeline that ingests synthetic sonar/telemetry-style sensor
data, validates and cleans it, transforms it into analytics-ready tables, and
produces a summary query and visualization.

Built as hands-on practice connecting a signal-processing/sensor-data background
to data engineering tooling (Python, SQL, pandas).

## Why synthetic data

The dataset is generated, not pulled from a real sensor network. This was a
deliberate choice to control for specific data quality problems (missing
values, duplicates, out-of-range readings, true anomalies) so the pipeline's
cleaning and validation logic could be built and tested against known issues.

## Architecture

**1. Raw layer** (`raw_sensor_readings` table)
The CSV is loaded exactly as generated, no cleaning. Columns: `timestamp`,
`sensor_id`, `amplitude`, `frequency`, `noise_level`, `anomaly_flag`.
Keeping an untouched raw layer means the cleaning logic can change later
without needing to re-pull source data.

**2. Staging layer** (`staging_sensor_readings` table)
- Drops exact duplicate rows
- Drops rows missing `amplitude` or `frequency` (can't analyze without them)
- Filters out impossible `noise_level` readings (a -999 sentinel value used
  to represent a bad sensor read, similar in spirit to NOAA's "MM" convention)
- Standardizes `timestamp` to a real datetime type
- Adds two calculated columns:
  - `snr` (signal-to-noise ratio): `amplitude / noise_level`
  - `amplitude_rolling_avg`: 3-reading rolling average per sensor, to smooth
    out single-point noise when looking at trends

**3. Analytics layer** (`analytics_sensor_hourly` table)
Aggregates to one row per sensor per hour: reading count, average amplitude,
average SNR, anomaly count, and anomaly rate (%). This is the table a
dashboard or report would query directly, rather than hitting raw data.

## Data quality checks

Run against the raw layer, before cleaning, since that's where you want to
catch and measure problems rather than after they've been silently dropped:

- **Null percentage** per column
- **Range constraints**: flags physically impossible readings (e.g. negative
  noise level)
- **Duplicate row detection**
- **Distribution drift check**: compares average amplitude in the first half
  of the time window vs. the second half, per sensor, as a simple way to
  catch sensor calibration drift

## Outputs

- `anomalous_sensors_query` (in `validate_and_report.py`): ranks sensors by
  overall anomaly rate
- `anomaly_rate_plot.png`: anomaly rate over time across all sensors

## Running it

```bash
python generate_raw_data.py     # creates raw_sensor_data.csv
python pipeline.py              # builds raw -> staging -> analytics layers in sensor_data.db
python validate_and_report.py   # runs validation checks, prints the query, saves the plot
```

## Design choices worth explaining

- **Why drop nulls instead of imputing them**: for a sensor reading like
  amplitude, making up a value risks hiding a real sensor problem. Dropping
  is the more conservative, defensible choice for a data quality pipeline;
  imputation would need a specific justification.
- **Why keep a separate raw layer instead of cleaning on ingest**: if a
  cleaning rule turns out to be wrong (too aggressive, missing a case), you
  can rebuild staging and analytics from raw without re-ingesting. This is
  the same logic behind dbt's staging/raw model separation.
- **Why SQLite instead of a real warehouse**: built for fast iteration and to
  focus on the pipeline logic itself. In production this would land in
  Snowflake with dbt models doing the staging/analytics transformation
  instead of a Python script, and a scheduler (Airflow, dbt Cloud) running
  it on a fixed cadence.
