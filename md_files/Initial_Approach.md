## Hurricanes–Refineries Analysis: Current Flow and Improvement Opportunities

### 1. Data Ingestion & Event Construction (`src/01_loading_checks.py`, `src/utils.py`)
- **What happens now:** The loader ingests merged price CSVs, reshapes refinery-region metrics to long format, resamples them to Friday-ending weeks, and parses IBTrACS tracks to assemble a Gulf Coast “event tape.” Shared helpers such as `build_event_window` expand each landfall into ±8-week rows before merging aggregated utilization, gross-input, and price series.
- **Why it’s not ideal:**  
  - **Storm detection** relies on a crude Gulf bounding box plus “nearest of three cities” Euclidean distance in degree units, so storms that never truly landfall in the U.S. can be mis-tagged and actual landfall timing/location can be off, contaminating every downstream plot.  
  - **Spatial averaging** collapses all Refinery_Region observations into one Gulf-wide value “for backward compatibility,” erasing the region-level signal the rest of the project tries to study.  
  - **Price harmonization** depends on substring heuristics and “first non-null wins,” mixing spot, futures, and regional benchmarks and injecting unnecessary measurement noise.
- **How to improve:** Rebuild the event tape with a proper haversine-based landfall detector (ideally against coastline polygons or production-weighted refineries), keep Refinery_Region granularity through the panel (capacity-weighted averages instead of simple means), and map price columns with an explicit metadata table before resampling.

### 2. Refinery Region Parsing & Locations (`src/07_parse_refinery_regions.py`, `src/06_refinery_weighted_locations.py`)
- **What happens now:** `07_parse_refinery_regions.py` normalizes verbose EIA headers to `main_refineries.csv` names and emits weekly Refinery_Region metrics. `06_refinery_weighted_locations.py` geocodes each refinery, weights by production share, and writes both region-level and PADD-level coordinates that `utils.load_refinery_locations` can load.
- **Why it’s not ideal:** The hard-won region-level fidelity is later discarded when `04_weather_analysis.py` aggregates everything to a single Gulf series; scripts also repeatedly merge utilization data with locations, inviting inconsistencies.
- **How to improve:** Persist a canonical table that already joins utilization, capacity weights, and coordinates per region-week. Downstream modules can then filter or weight regions directly, and the storm-distance analysis can reference real region-specific outcomes.

### 3. Exploratory Analysis (`src/03_exploratory_analysis.py`)
- **What happens now:** Produces sanity plots (coverage, distributions, price trends) and computes simple correlations between regional utilization and fuel prices for 2000–2025, exporting figures for reports.
- **Why it’s not ideal:** Correlations are run on raw levels with heavy serial correlation and no deseasonalization, so macro cycles dominate. Each region is also treated equally despite large capacity differences, muting highly exposed clusters.
- **How to improve:** Difference or deseasonalize utilization (e.g., remove a moving average), convert prices to returns relative to a control benchmark, and weight correlations by regional capacity so the summary reflects actual production risk.

### 4. Weather & Event Analysis (`src/04_weather_analysis.py`)
- **What happens now:** Builds the ±8-week event panel, plots average utilization/gross-input paths, splits events by intensity bins, computes event-level drops (baseline vs min and recovery), and correlates those drops with max wind speed and price changes (week 0 to +2). It also writes markdown summaries and optional pairplots.
- **Why it’s not ideal:**  
  - **Aggregation bias:** Because the panel is Gulf-wide, intensity splits and scatter plots effectively recycle the same series; no regional heterogeneity survives, so relationships are muted by construction.  
  - **Event overlap:** Baseline (−8 to −3) and impact (−2 to +2) windows overlap across consecutive storms and seasonal turnarounds, so “drop_pp” often captures maintenance seasonality rather than hurricane shocks.  
  - **Price linkage:** RBOB/ULSD moves are raw level differences without inflation adjustment, unit alignment, or control products, making the correlations track broader energy-market drift.
- **How to improve:** Keep region-level data in the panel, run within-week comparisons of hit vs non-hit regions (event-study/DID), enforce non-overlapping or residualized baselines, and express price moves as percentage returns relative to a benchmark crack spread.

### 5. Storm Distance Analysis (`src/05_storm_distance.py`)
- **What happens now:** Loads `event_impacts_summary.csv`, production-weighted region centroids, and landfall points, computes haversine distances for each storm–region pair, and plots drop vs distance alongside geographic heat maps.
- **Why it’s not ideal:** The event impacts summary only contains Gulf-wide drops, so the same `drop_pp` is repeated for every region in a storm; the scatter plot cannot show decay and the map colors regions uniformly. Landfall classification bins (TX/LA/MS-AL) are based on rigid longitude cuts, so boundary storms can be mislabeled.
- **How to improve:** Recompute event impacts per Refinery_Region (or per refinery cluster) and merge those into the distance table before plotting. Use shapely/geodesic buffers around actual refinery clusters to classify landfalls more accurately than static longitude thresholds.

### 6. Price/Impact Reporting
- **What happens now:** Markdown summaries (`corr_weather_utilization.md`, `event_level_summary.md`) echo mean drops, correlations, and price changes, noting that the relationships are descriptive.
- **Why it’s not ideal:** The metrics are still interpreted as causal despite lacking controls, robust standard errors, or out-of-sample validation. The markdown templates manually swap “N/A” strings, which is brittle and duplicates logic from the analysis scripts.
- **How to improve:** Move from descriptive charts to explicit panel regressions (event-study or DID) with storm and week fixed effects plus capacity weights, report confidence intervals, and generate markdown directly from structured regression outputs so the narrative mirrors statistical strength.

### 7. Recommended Roadmap
1. **Rebuild the event tape with precise landfall detection and retain region-level utilization in the panel.** This addresses the root spatial noise and lets downstream modules exploit heterogeneity.  
2. **Deseasonalize utilization and express price moves as relative metrics before computing drops or correlations.** That isolates hurricane shocks from maintenance cycles and broader commodity trends.  
3. **Implement region-level event studies or regressions (distance, intensity, DID) with proper standard errors.** Once region-specific outcomes exist, distance decay, intensity splits, and price links become interpretable gradients rather than recycled Gulf averages.
