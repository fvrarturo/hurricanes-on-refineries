## Hurricanes & Refinery Resilience – Final Methodology Summary

This document consolidates every analytical component in `hurricanes_refineries`, detailing data sources, models, visualizations, and the rationale behind each technique. It covers the hurricane-focused pipeline, the newly added NOAA average-wind modules, and the core exploratory tooling.

---

### 1. Data Foundations

#### 1.1 Prices & Refineries (`src/01_loading_checks.py`)
- **What it does:** Ingests split price CSVs (each product separately) plus refinery utilization from EIA, and harmonizes hurricane events from IBTrACS.
- **Outputs:** 
  - `artifacts/prices_clean.parquet` (daily, all products retained),
  - `artifacts/prices_weekly_wide.parquet` (weekly pivot per product),
  - `artifacts/refinery_regions_weekly.parquet`,
  - `artifacts/event_tape.csv`,
  - `artifacts/panel_refinery_prices.csv` (Gulf regions × storms × weeks).
- **Notable techniques:** 
  - Column auto-renaming based on the source file (e.g., “Crude Oil - Brent - Europe”).
  - Shared utility `build_event_window()` to expand ±8‑week neighborhoods.
- **Pros/Cons:** 
  - **Pros:** Keeps every product, standardizes weekly alignment, robust to missing NetCDF components.
  - **Cons:** Still relies on heuristics for event landfalls (centers on Houston/Port Arthur/New Orleans); no directional wind data at this stage.

#### 1.2 Refinery Geography (`src/06_refinery_weighted_locations.py`)
- **Purpose:** Computes production-weighted centroids and spreads for each Refinery_Region, feeding the spatial analyses.
- **Outputs:** `refinery_region_locations_weighted.csv`, `refinery_locations_weighted.csv`.

---

### 2. Exploratory Analyses

#### 2.1 Price/Utilization EDA (`src/03_exploratory_analysis.py`)
- **Datasets used:** `prices_clean.parquet`, `prices_weekly_wide.parquet`, `refinery_regions_weekly.parquet`, `panel_refinery_prices.csv`.
- **Visuals:** 
  - Utilization coverage (active region counts),
  - Region-level utilization timelines,
  - Price overlays for *all* products (daily),
  - Massive price small-multiples,
  - Correlation heatmaps (utilization vs every price product),
  - Regression grid: utilization vs each product price (aggregated and region-level, with fitted OLS lines).
- **Models/Techniques:** 
  - Statsmodels OLS regressions with utilization as the dependent variable.
  - Weekly merges on `week` to align price/regional series.
- **Pros/Cons:**
  - **Pros:** Maintains full product granularity; supports region-level diagnostics.
  - **Cons:** Still purely descriptive (no causal identification); some price series sparse.

#### 2.2 Average-Wind EDA (B-Series)

##### B01 – Loading NOAA Wind (`src/B01_loading_avg_wind.py`)
- **Scope:** Reads all `uwnd`/`vwnd` NetCDFs ≥ 2000, handles varying dimension names, computes wind speed.
- **Outputs:** `wind_speed_long.parquet`, `wind_speed_weekly.parquet`.
- **Challenges:** Many NOAA files lack lat/lon metadata or are corrupted; script now skips missing components gracefully.

##### B02 – Region/Radii Wind Features (`src/B02_exploratory_analysis.py`)
- **Inputs:** `wind_speed_weekly.parquet`, `refinery_region_locations_weighted.csv`, `refinery_regions_weekly.parquet`.
- **Method:** For each Refinery_Region:
  - Derives radii from centroid spreads (σ, 2σ) plus fixed radii (150/300/500 km).
  - Computes weekly average wind speed inside each radius.
  - Joins back to weekly utilization and creates an “ALL regions” aggregate.
- **Output:** `refinery_region_wind_weekly.parquet`.

##### B03 – Wind vs Utilization (`src/B03_avg_wind_analysis.py`)
- **Plots:**
  1. **Scatter panels** per region for each radius (utilization vs avg wind).
  2. **Regression summaries** (`regression_summary_<radius>.csv`) – statsmodels OLS.
  3. **High-wind event studies** – z-score ≥ 2 triggers ±4 week profiles plotted per region/radius.
- **Pros/Cons:** 
  - **Pros:** Captures continuous weather exposure beyond named storms; flexible radii choices.
  - **Cons:** Still uses isotropic circles; does not yet account for directional winds or land–sea barriers.

---

### 3. Hurricane/Event Analyses

#### 3.1 Event-Level Panel (`src/04_weather_analysis.py`)
- **Role:** Builds the master panel used by `05_storm_distance.py` and any hurricane event study.
- **Steps:** 
  - Filters events (2000–2025),
  - Cross-joins each storm-week with all Gulf regions,
  - Merges utilization, gross input, and *all* price products,
  - Computes event metrics per (storm, region): baseline, drop, recovery, price deltas.
- **Outputs:** `panel_refinery_prices.csv`, `event_impacts_summary.csv`.
- **Note:** Visualization sections are currently commented out—script now focuses on data assembly.
- **Pros/Cons:** 
  - **Pros:** Region-level detail preserved; straightforward link to price data.
  - **Cons:** Landfall detection still heuristic; price deltas only computed for classic products unless `price_changes_by_storm.csv` is provided.

#### 3.2 Spatial Distance & Price Response (`src/05_storm_distance.py`)
- **Inputs:** `event_impacts_summary.csv`, `panel_refinery_prices.csv`, refinery location files, optional `price_changes_by_storm.csv`.
- **Outputs/Plots:**
  1. Distance vs utilization drop scatter + bin means (`fig_drop_vs_distance.png`),
  2. Geographic heat maps of average drop per region,
  3. Landfall frequency charts by region/decade,
  4. Wind vs distance heatmap,
  5. Regression (drop ~ distance + wind + region dummies) with summary markdown,
  6. If price deltas exist, product-specific price-response plots (per region).
- **Pros/Cons:** 
  - **Pros:** Provides direct spatial interpretation; uses region/event granularity from earlier steps.
  - **Cons:** Price-response extension depends on having precomputed `delta_*` columns; distance uses region centroids (no sub-region variation within a region).

---

### 4. Event vs Continuous Perspective
| Analysis | Data | Focus | Model/Plot |
|----------|------|-------|-----------|
| `04_weather_analysis.py` | Event panel | Storm-level drops & price shifts | Utilization drop metrics, (optional) price paths |
| `05_storm_distance.py` | Event impacts + locations | Distance & wind vs drop | Scatter/binned plots; OLS with region dummies |
| `B03_avg_wind_analysis.py` | Weekly wind features | Continuous wind vs utilization | Region-level scatter, OLS, z-score event study |

Each module builds on the preceding artifacts. Together they allow comparisons like:
- Are named storms the only periods with utilization dips, or do “ambient” high-wind weeks produce similar behavior?
- How do price reactions differ by product when drops occur, and does distance/wind intensity explain them?
- Which radius best captures refinery exposure (σ vs 300km vs 500km) for wind-driven disruptions?

---

### 5. Implementation Highlights & Code Snippets

#### 5.1 Weekly Wind Masking (B02)
```python
radii = compute_dynamic_radii(region_row)
distances = haversine_km(lat_c, lon_c, grid["lat"].values, grid["lon"].values)
for label, radius_km in radii:
    mask = distances <= radius_km
    grid_ids = grid.loc[mask, "grid_id"]
    subset = wind_weekly[wind_weekly["grid_id"].isin(grid_ids)]
    agg = subset.groupby("week")[["avg_wind_speed", "avg_uwnd", "avg_vwnd"]].mean()
```
**Why:** easy to extend to additional radii or direction-specific filters.

#### 5.2 Hurricane Event Metrics (04)
```python
baseline = util_data_storm[util_data_storm["rel_week"].between(-8, -3)]["op_util_rate"].mean()
min_util = util_data_storm[util_data_storm["rel_week"].between(-2, 2)]["op_util_rate"].min()
drop_pp = min_util - baseline
```
**Purpose:** replicates classic event-study definitions, now stored per region.

#### 5.3 Distance Scatter (05)
```python
ref_event_df["distance_bin"] = (ref_event_df["distance_km"] // 50) * 50
bin_means = ref_event_df.groupby("distance_bin")["drop_pp"].mean()
ax.scatter(valid_data["distance_km"], valid_data["drop_pp"], c=valid_data["max_wind_kt"],...)
```
**Goal:** visualize attenuation of refinery impact with distance; color-coded by wind intensity.

#### 5.4 Wind Event Study (B03)
```python
subset["wind_z"] = (subset["region_avg_wind_speed"] - subset["region_avg_wind_speed"].mean()) / subset["region_avg_wind_speed"].std()
events = subset[subset["wind_z"] >= threshold]["week"]
window_df = build_event_window(event_weeks, k=window)
```
**Benefit:** consistent event-window infrastructure between hurricanes and generic wind shocks.

---

### 6. Strengths & Limitations

| Module | Strength | Limitation |
|--------|----------|------------|
| `03_exploratory_analysis.py` | All price products included; region-level correlations/regressions | Descriptive, no causal controls; daily noise |
| `04_weather_analysis.py` | Region-level event metrics, merged price panel | Landfall detection heuristic; price deltas limited to select products |
| `05_storm_distance.py` | Visual/regression view of distance & intensity; optional price responses | Requires `price_changes_by_storm.csv` to exploit new price columns |
| B-series wind pipeline | Handles continuous weather exposure; flexible radii; z-score events | NetCDF gaps/corrupt files reduce coverage; only scalar wind speed (no direction yet) |

---

### 7. Recommended Next Steps
1. **Price change derivation** – add a script to compute `delta_<product>` per storm so the price-response sections in `05_storm_distance.py` are populated.
2. **Landfall detection upgrade** – replace nearest-city approach with coastline shapefiles or actual min-distance calculations to refinery clusters.
3. **Directional wind metrics** – use `avg_uwnd`/`avg_vwnd` components to assess cross/along-shore impacts, not only wind magnitude.
4. **Lagged responses** – extend B03 to test whether utilization reacts with 1–2 week lags to sustained wind anomalies.

---

### 8. Repository Map
```
hurricanes_refineries/
├── data/
│   ├── Prices/
│   ├── Refineries/
│   └── avg_wind/
├── artifacts/
│   ├── prices_clean.parquet, prices_weekly_wide.parquet
│   ├── refinery_regions_weekly.parquet, refinery_region_locations_weighted.csv
│   ├── event_tape.csv, panel_refinery_prices.csv, event_impacts_summary.csv
│   ├── wind_speed_long.parquet, wind_speed_weekly.parquet
│   └── refinery_region_wind_weekly.parquet
├── reports/
│   ├── initial_exploratory_analysis/
│   ├── initial_storm_distance_analysis/
│   └── avg_wind_analysis/
└── src/
    ├── 01_loading_checks.py, 03_exploratory_analysis.py
    ├── 04_weather_analysis.py, 05_storm_distance.py
    ├── 06_refinery_weighted_locations.py
    ├── B01_loading_avg_wind.py, B02_exploratory_analysis.py, B03_avg_wind_analysis.py
    └── utils.py
```

Everything described here has corresponding figures deposited in `reports/`, parquet files in `artifacts/`, and reproducible scripts in `src/`. This summary can guide future readers through the methodology and highlight where to plug in new analytics (e.g., price shocks, broader weather data).
