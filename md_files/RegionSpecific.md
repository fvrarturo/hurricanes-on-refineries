## Region-Level Pipeline Updates

### Why
The previous workflow collapsed all Refinery_Region observations into a single Gulf Coast aggregate when building the event panel. Every downstream chart, regression, and distance check therefore reused the same Gulf-wide time series, hiding the heterogeneity across the 13–14 refinery clusters. The following changes keep those regions separate from ingestion through the weather and spatial analyses.

### Source Updates
1. **`src/01_loading_checks.py`**
   - When creating the ±8-week event panel, the script now cross-joins each storm-week with the full list of PADD3 Refinery_Regions and merges utilization/gross-input data on (`week`, `region`). Aggregation only happens if granular data are missing, and a `region` column is always added so later stages can rely on it.
2. **`src/04_weather_analysis.py`**
   - Rebuilt the panel-construction step to mirror the loader logic: maintain region-level utilization/input series, replicate price data per region, and save the enriched panel.
   - Every visualization that formerly plotted a single Gulf line now overlays all region paths (light lines) under the Gulf average (bold line). Intensity splits and case studies highlight each region separately.
   - Event-impact calculations are computed per `(storm_id, region)` pair; the resulting `event_impacts_summary.csv` includes the region key, so regressions and markdown summaries quote region-event counts and correlations.
   - Price-response scatter plots and case-study charts deduplicate prices by week but keep per-region utilization, ensuring consistent comparisons.
3. **`src/05_storm_distance.py`**
   - The distance table now merges event impacts on (`storm_id`, `region`), so each refinery-region pair carries its own drop/recovery values instead of reusing a Gulf average. Distance plots and heat maps therefore reflect the actual spatial gradients.

### Result
- `artifacts/panel_refinery_prices.csv` is region-granular from end to end.
- `event_impacts_summary.csv` contains one record per region-event, enabling distance, intensity, and price-link analyses to work with the full 13–14 Gulf regions without manual rework.
