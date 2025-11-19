# Data Sources and Preprocessing

## Project Title
**Modeling the Impact of Hurricanes on Offshore Oil Refineries and Fuel Prices**

### Author
Arturo Favara  
Quantitative Research (Commodities) — Balyasny Asset Management Interview Project  
_Last updated: November 2025_

---

## 1. Overview

This document summarizes the datasets used and the preprocessing work completed so far.  
The goal of the project is to study how **tropical cyclones** (hurricanes) impact **offshore oil production** and **refinery operations**, and how these disruptions propagate to **energy prices** (crude oil, gasoline, diesel, etc.).

The focus region is the **U.S. Gulf Coast (PADD 3)** — the key area for U.S. refinery capacity and offshore production exposure.

---

## 2. Data Sources

| Category | Dataset | Source | Format | Coverage | Description |
|-----------|----------|---------|----------|-------------|--------------|
| **Hurricanes** | **HURDAT2 (since 1851)** | NOAA National Hurricane Center | `.txt` | 1851–present | Official Atlantic Basin best track data; includes positions, intensity (wind, pressure), and landfall indicators. Used for historical consistency and long-term trends. |
| | **IBTrACS (since 1980)** | NOAA National Centers for Environmental Information (NCEI) | `.nc` (NetCDF4) | 1980–2025 | Global multi-agency tropical cyclone database with harmonized variables. Used for modern events (post-1980) with detailed wind radii and agency data (e.g., NHC, JMA). |
| **Energy Prices** | **Crude_US_EU.xls** | U.S. Energy Information Administration (EIA) | `.xls` | 1980s–2025 | Spot prices for U.S. and European benchmark crude oils (WTI, Brent). |
| | **Conv_Gasoline.xls** | EIA | `.xls` | 1986–2025 | Conventional gasoline spot prices. |
| | **Heating_Oil.xls** | EIA | `.xls` | 1980s–2025 | No. 2 Heating Oil spot prices. |
| | **Kerosene_Fuel.xls** | EIA | `.xls` | 1980s–2025 | Jet fuel (kerosene-type) spot prices. |
| | **Low_Sulfur_Diesel.xls** | EIA | `.xls` | 1980s–2025 | Ultra-low-sulfur diesel fuel spot prices. |
| | **Propane.xls** | EIA | `.xls` | 1980s–2025 | Propane prices for residential and wholesale markets. |
| **Refinery Metrics** | **Refineries_Gross_Input.xls** | EIA | `.xls` | 1985–2025 | Total crude input to atmospheric distillation units (monthly). |
| | **Refineries_Op_Util_Rate.xls** | EIA | `.xls` | 1985–2025 | Refinery operable utilization rate (%). |
| | **Refineries_Operable.xls** | EIA | `.xls` | 1985–2025 | Operable refinery capacity. |
| | **Refineries_Operating.xls** | EIA | `.xls` | 1985–2025 | Currently operating capacity. |
| | **Refineries_Idle.xls** | EIA | `.xls` | 1985–2025 | Idle operable capacity. |

> **Note:** Refinery utilization data is aggregated at PADD3/region level. However, **refinery locations** are now based on individual facility coordinates from `main_refineries.csv`, with production-weighted PADD centers for improved geolocation precision. Distance calculations use individual refinery locations (31 Gulf Coast refineries) for granular analysis.

---

## 3. Data Processing Summary

### 3.1 Environment
A dedicated Python virtual environment was created with:
- `pandas`, `numpy` — data manipulation
- `matplotlib` — plotting
- `xarray`, `netCDF4` — reading NetCDF (IBTrACS)
- `openpyxl`, `xlrd` — legacy Excel compatibility

### 3.2 Scripts Implemented
| Script | Description |
|---------|--------------|
| `data/initial_data_cleaning/merge_prices.py` | Merges all price files into a wide-format dataset (`data/Prices/prices_merged.csv`) with one column per product type. Creates a date range from 1980-01-01 to 2025-12-31, fills missing dates with NaN, and drops rows where all price columns are NaN. |
| `data/initial_data_cleaning/merge_refineries.py` | Merges all refinery metric files into a single dataset (`data/Refineries/refineries_merged.csv`) with all metrics per date per refinery region. Columns are named as `{region}_{metric}` (e.g., `PADD3_Gross_Input`, `PADD3_Op_Util_Rate`). |
| `data/initial_data_cleaning/combine_prices.py` | Legacy script that concatenates price files (deprecated in favor of `merge_prices.py`). |
| `data/initial_data_cleaning/combine_refineries.py` | Legacy script that concatenates refinery files (deprecated in favor of `merge_refineries.py`). |
| `data/initial_data_cleaning/analyze_hurricanes.py` | Parses and summarizes both HURDAT2 and IBTrACS datasets into tidy tables for later event-level matching. |
| `data/initial_work/geomatch_refineries.py` | **Legacy**: Extracts region identifiers from merged refinery file and calculates approximate coordinate ranges (bounding boxes) for each region. Maps regions to states and computes lat/lon bounds. East Coast uses a larger bounding box covering multiple states. Outputs CSV and GeoJSON with region-level coordinate ranges. |
| `src/06_refinery_weighted_locations.py` | **Preferred**: Processes `main_refineries.csv` to calculate production-weighted PADD centers. Geocodes individual refinery locations, calculates production percentages per PADD (`Tot_Prod_Pct_Padd`), and computes weighted mean lat/lon. Creates `artifacts/refinery_locations_weighted.csv` and `artifacts/main_refineries_geocoded.csv`. |

The merged files (`prices_merged.csv` and `refineries_merged.csv`) are the primary cleaned datasets used for analysis.

---

## 4. Outputs Produced

| File | Description |
|------|--------------|
| `data/Prices/prices_merged.csv` | Wide-format merged price dataset with one column per product type (Conv_Gasoline, Crude_US, Heating_Oil, Kerosene_Fuel, Low_Sulfur_Diesel, Propane). Date range covers available data (1986-2025), with NaN for missing values. Rows with all NaN price columns are dropped. |
| `data/Refineries/refineries_merged.csv` | Wide-format merged refinery dataset with all metrics per date per refinery region. Columns follow pattern `{region}_{metric}` (e.g., `PADD3_Gross_Input`, `US_Total_Op_Util_Rate`). Monthly data from 1985-2025. |
| `data/Refineries/all_refineries_combined.csv` | Legacy combined file (deprecated, use `refineries_merged.csv` instead). |
| `data/Hurricanes/hurdat2_since1851.txt` | Raw NOAA hurricane track data (historical). |
| `data/Hurricanes/IBTracs_since1980.nc` | Multi-agency NetCDF hurricane dataset. |
| `artifacts/` | Intermediate cleaned files (`prices_clean.parquet`, `refinery_padd3_weekly.parquet`, etc.) and event tables. |
| `artifacts/refinery_locations_weighted.csv` | **Preferred**: Production-weighted PADD centers calculated from individual refinery locations. Contains lat/lon centers weighted by production capacity, plus standard deviations. |
| `artifacts/main_refineries_geocoded.csv` | Individual refinery locations (79 refineries) with geocoded coordinates and production percentages per PADD. |
| `artifacts/refinery_locations_best.csv` | **Fallback**: Region-level coordinate ranges (bounding boxes) for refinery regions extracted from merged file. Contains lat/lon centers and bounds for PADD regions and sub-regions. |
| `artifacts/refinery_locations_best.geojson` | GeoJSON representation of region bounding boxes for mapping. |

---

## 5. Status of Work

| Task | Status | Notes |
|------|--------|-------|
| Set up virtual environment | ✅ Completed | Python 3.12 venv with required packages installed |
| Data ingestion | ✅ Completed | All hurricane, price, and refinery files loaded and inspected |
| Parsing hurricane data (HURDAT2, IBTrACS) | ✅ Partial | Structure parsed and variables reviewed; event selection next |
| Merging price data | ✅ Completed | Wide-format dataset with one column per product type, date range 1980-2025, saved as `prices_merged.csv` |
| Merging refinery data | ✅ Completed | Wide-format dataset with all metrics per date per refinery region, saved as `refineries_merged.csv` |
| Region geocoding | ✅ Completed | **Legacy**: Extracted region identifiers from merged file, calculated coordinate ranges (bounding boxes) for each region. Maps regions to states and provides approximate lat/lon bounds for spatial analysis. |
| Production-weighted geolocation | ✅ Completed | **Current**: Processes individual refinery locations from `main_refineries.csv`. Geocodes 79 refineries, calculates production-weighted PADD centers, and uses individual refinery coordinates (31 Gulf Coast refineries) for precise distance calculations. Provides 4,247 refinery-event pairs for granular analysis. |
| Preliminary quality checks | ✅ Completed | Missing values, date formats, duplicates handled |
| Exploratory alignment | 🔄 In progress | Will align hurricanes to refinery and price data (±7 days around landfall) |
| Visualization and descriptive stats | 🔜 Next step | As defined in `03_initial_explo.md` |

---

## 6. Next Steps

1. Filter hurricane events to Gulf Coast storms (within defined lat/lon box).  
2. Align refinery utilization and price data weekly around hurricane landfall dates.  
3. Generate descriptive plots:
   - Mean refinery utilization and price trajectories around events
   - Scatter of storm intensity vs refinery utilization change
   - Case studies (Katrina 2005, Harvey 2017, Ida 2021)
4. Produce `reports/quick_takeaways.md` summarizing initial patterns.

---

## 7. References

- **NOAA National Hurricane Center** – HURDAT2 Best Track Dataset  
  [https://www.nhc.noaa.gov/data/#hurdat](https://www.nhc.noaa.gov/data/#hurdat)
- **NOAA NCEI** – International Best Track Archive for Climate Stewardship (IBTrACS)  
  [https://www.ncei.noaa.gov/products/international-best-track-archive](https://www.ncei.noaa.gov/products/international-best-track-archive)
- **EIA (Energy Information Administration)** – Petroleum & Other Liquids  
  [https://www.eia.gov/dnav/pet/](https://www.eia.gov/dnav/pet/)