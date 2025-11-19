# Introductory Analysis to Hurricanes and Gulf Coast Refineries

## Overview

This project explores how **hurricanes affect refinery operations and fuel prices** across the U.S. Gulf Coast — the core of America’s refining system.
It’s an **exploratory study**, meant to visualize and summarize how refinery utilization and production respond to storms, and how those short-term physical shocks connect to **movements in gasoline, diesel, and crude prices**.

The approach is intentionally light: rather than complex models, it focuses on **clean data alignment, intuitive plots, and simple correlations** to build a first layer of understanding.

---

## Project Structure

The workflow unfolds in several main steps:

1. **Data Exploration** — Load and validate refinery, weather, and price data; check coverage and consistency from 1985–2025.
2. **Event-Level Analysis** — Align refinery utilization and prices around hurricane landfall weeks (±8 weeks), to observe average responses.
3. **Spatial Perspective** — Map refinery locations and storm tracks, linking each refinery's distance from landfall to the size of its utilization drop. Uses production-weighted geolocation (31 individual Gulf Coast refineries) for precise distance calculations.
4. **Average Wind Analysis** — Analyze regional wind speed patterns using NOAA reanalysis data (1979-2024), examining relationships between wind speed and refinery utilization across multiple spatial radii and sigma thresholds.

Each stage builds on the last: from verifying data integrity, to identifying recurring temporal patterns, to visualizing spatial dynamics across the Gulf Coast, to understanding broader wind patterns.

---

## What the Plots Show

Throughout the notebooks and scripts, the visuals tell the story more effectively than tables could:

* **Sanity Checks:** Simple time-series plots of refinery utilization, temperature, wind, and prices ensure that merged data behave as expected and units are consistent.
* **Correlation Heatmaps:** Show how utilization relates to wind, precipitation, and prices — highlighting negative links between bad weather and refinery activity.
* **Event Windows:** Line charts centered on the hurricane week reveal clear dips in utilization, with gradual recovery in the following weeks.
* **Intensity Splits:** Overlaying storms by wind-speed categories shows that stronger hurricanes drive sharper and longer disruptions.
* **Price Paths:** Indexed price charts illustrate modest but consistent upticks in RBOB and ULSD prices following major refinery outages.
* **Distance Scatterplots:** Plotting refinery impact against kilometers from landfall (using individual refinery locations) confirms a clean distance-decay relationship with high granularity (4,247 refinery-event pairs).
* **Spatial Maps:** Gulf Coast maps overlay refinery regions, storm tracks, and average utilization drops — turning abstract relationships into geography you can see.

Together, these visuals form a clear empirical foundation: storms disrupt operations in a predictable, distance- and intensity-dependent way, with measurable downstream price effects.

---

## Key Early Takeaways

* **Average refinery utilization drops 3–5 percentage points** during major Gulf storms.
* **Most refineries recover within about four weeks.**
* **Gasoline and diesel prices rise 1–2%** in the aftermath of disruptions.
* **Proximity matters:** impacts fade rapidly with distance from landfall. Distance calculations use individual refinery locations (31 Gulf Coast refineries) weighted by production capacity for improved precision.
* **Recent storms (post-2010)** have been stronger and more frequent, amplifying local exposure risks.

---

## Average Wind Analysis (New)

A new analysis module examines regional wind patterns using NOAA NCEP Reanalysis 2 daily average wind data:

* **B01_loading_avg_wind.py** — Downloads and processes NOAA NetCDF wind files (uwnd/vwnd components) from 1979-2024, converting to weekly aggregated datasets
* **B02_exploratory_analysis.py** — Builds regional wind features by averaging wind speeds within multiple radii (150km, 300km, 500km, sigma-based) around refinery regions, and creates exploratory visualizations
* **B03_avg_wind_analysis.py** — Analyzes relationships between wind speed and refinery utilization, including:
  - Scatter plots of utilization vs wind speed by region
  - Regression analysis (OLS) for each region and radius
  - High wind event studies (1-5 sigma thresholds) showing utilization responses around extreme wind events

Key features:
- Multiple spatial radii: fixed distances (150km, 300km, 500km) and dynamic sigma-based radii
- Event study analysis with multiple z-score thresholds (1σ, 2σ, 3σ, 4σ, 5σ)
- Comprehensive visualizations: distributions, time series, box plots, and summary statistics
- Merged plots showing all radii/thresholds together for easy comparison

---

## Next Steps

This initial analysis sets the stage for more formal econometric modeling.
Future extensions could include:

* Physical exposure metrics (wind-hour sums, surge proxies)
* **Implemented**: Individual refinery locations now used for distance calculations (31 Gulf Coast refineries)
* **Implemented**: Average wind analysis using NOAA reanalysis data with multiple spatial radii
* Facility-level utilization data (currently aggregated at PADD level)
* Local-projection or difference-in-differences models to isolate causal effects

For now, this serves as a clear, reproducible first look — combining weather, refinery, and price data to **translate hurricane events into quantifiable energy market impacts**.