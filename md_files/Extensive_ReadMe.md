# Hurricanes and Offshore Oil Refineries: Impact Analysis

## Project Overview

This project analyzes the relationship between hurricane events and their impacts on offshore oil refineries, with a focus on utilization rates, production, and fuel prices. The analysis examines Gulf Coast hurricanes from 2000-2025 and quantifies how storm intensity, proximity, and regional factors affect refinery operations and downstream price movements.

## Research Questions

1. **Spatial Impact**: How does distance from hurricane landfall affect refinery utilization and production?
2. **Intensity Effects**: What is the relationship between storm intensity (wind speed) and refinery disruption?
3. **Price Dynamics**: How do refinery disruptions translate to changes in fuel prices (RBOB, ULSD, WTI)?
4. **Regional Patterns**: Are there regional differences in vulnerability and recovery across the Gulf Coast?
5. **Temporal Trends**: How have hurricane impacts on refineries evolved over time?

## Project Structure

```
Hurricanes_by_Refineries/
├── data/
│   ├── Hurricanes/          # Hurricane track data (HURDAT2, IBTrACS)
│   ├── Prices/              # Fuel price data (daily, multiple products)
│   ├── Refineries/          # Refinery utilization and production data
│   ├── initial_data_cleaning/  # Data merging scripts
│   ├── initial_work/        # Geospatial matching scripts
│   └── Sources_Preprocessing.md  # Data source documentation
├── src/
│   ├── 01_loading_checks.py        # Data loading and cleaning
│   ├── 03_exploratory_analysis.py  # Initial exploratory analysis
│   ├── 04_weather_analysis.py       # Weather and hurricane event analysis
│   ├── 05_storm_distance.py        # Spatial distance analysis
│   ├── 06_refinery_weighted_locations.py  # Production-weighted geolocation
│   └── utils.py                    # Helper functions
├── artifacts/               # Processed data files (Parquet, CSV)
├── reports/                 # Analysis outputs organized by phase
│   ├── initial_exploratory_analysis/
│   ├── initial_weather_event_analysis/
│   └── initial_storm_distance_analysis/
└── venv/                    # Python virtual environment
```

## Data Sources

### Hurricane Data

1. **IBTrACS (International Best Track Archive for Climate Stewardship)**
   - File: `data/Hurricanes/IBTracs_since1980.nc`
   - Format: NetCDF4/HDF5
   - Coverage: Global tropical cyclones since 1980
   - Key variables: `usa_lat`, `usa_lon`, `usa_wind`, `iso_time`, `name`, `sid`
   - Used for: Storm track extraction, landfall identification, intensity metrics

2. **HURDAT2**
   - File: `data/Hurricanes/hurdat2_since1851.txt`
   - Format: Plain text with structured headers and data entries
   - Coverage: Atlantic hurricanes since 1851
   - Used for: Historical context and validation

### Price Data

- **Source**: Multiple Excel files in `data/Prices/`
- **Products**: 
  - Crude Oil (WTI)
  - Conventional Gasoline (RBOB)
  - Low Sulfur Diesel (ULSD)
  - Heating Oil
- **Frequency**: Daily prices
- **Processing**: Merged into `data/Prices/prices_merged.csv` (wide format: date + one column per product)
- **Date Range**: 1980-2025

### Refinery Data

- **Source**: Multiple Excel files in `data/Refineries/`
- **Metrics**:
  - Operating Utilization Rate (Op_Util_Rate)
  - Gross Input
  - Additional operational metrics
- **Geographic Coverage**: PADD3 (Gulf Coast) and other regions
- **Frequency**: Weekly data
- **Processing**: Merged into `data/Refineries/refineries_merged.csv` (wide format: date + region_metric columns)
- **Date Range**: 1985-2025

## Data Processing Pipeline

### 1. Initial Data Cleaning

**Scripts**: `data/initial_data_cleaning/merge_prices.py`, `merge_refineries.py`

**Price Merging** (`merge_prices.py`):
- Reads individual Excel files for each product type
- Extracts date and price columns
- Creates common date index (1980-01-01 to 2025-12-31)
- Fills missing values with NaN
- Drops rows where all price columns are NaN
- Output: `data/Prices/prices_merged.csv` (wide format)

**Refinery Merging** (`merge_refineries.py`):
- Reads individual Excel files for each metric
- Extracts region identifiers (e.g., PADD3, GulfCoast_9)
- Creates `{region}_{metric}` column names
- Merges all metrics on date
- Ensures unique column names
- Output: `data/Refineries/refineries_merged.csv` (wide format)

### 2. Data Loading and Cleaning

**Script**: `src/01_loading_checks.py`

**Key Steps**:
1. **Price Data**:
   - Loads `prices_merged.csv`
   - Melts to long format (date, product, price)
   - Converts prices to numeric, filters valid range (0-1000)
   - Saves: `artifacts/prices_clean.parquet`

2. **Refinery Data**:
   - Loads `refineries_merged.csv`
   - Extracts PADD3 metrics (Op_Util_Rate, Gross_Input)
   - Melts to long format (date, metric, padd, value)
   - Resamples to weekly frequency (W-FRI, forward-filled)
   - Saves: `artifacts/refinery_padd3_weekly.parquet`

3. **Hurricane Data**:
   - Loads IBTrACS NetCDF file
   - Filters to North Atlantic basin storms
   - Extracts USA track data (lat, lon, wind, time)
   - Identifies landfall points (minimum distance to key cities: Houston, Port Arthur, New Orleans)
   - Calculates max wind speed within ±24h of landfall
   - Creates event tape with storm metadata
   - Saves: `artifacts/event_tape.csv`

4. **Event Panel Creation**:
   - Builds ±8-week event window around each landfall
   - Merges refinery utilization and gross input data
   - Merges price data (WTI, RBOB, ULSD)
   - Converts all dates to weekly (W-FRI) frequency
   - Saves: `artifacts/panel_refinery_prices.csv`

### 3. Geospatial Matching

**Script**: `data/initial_work/geomatch_refineries.py`

**Purpose**: Map refinery regions to precise geographic coordinates using production-weighted locations

**Approach** (Two Methods):

**Method 1: Production-Weighted Locations** (Preferred, `src/06_refinery_weighted_locations.py`):
- Uses `main_refineries.csv` with actual refinery locations and production capacities
- Geocodes each refinery location to precise lat/lon coordinates
- Calculates production percentage per PADD (`Tot_Prod_Pct_Padd`)
- Computes production-weighted mean lat/lon per PADD:
  - Weighted by `Tot_Prod_Pct_Padd` (larger refineries have more influence)
  - Also calculates weighted standard deviations (`lat_std`, `lon_std`)
- For distance analysis, uses individual refinery locations (31 Gulf Coast refineries)
- Outputs:
  - `artifacts/refinery_locations_weighted.csv` (Production-weighted PADD centers)
  - `artifacts/main_refineries_geocoded.csv` (All refineries with coordinates)

**Method 2: Region-Based Bounding Boxes** (Fallback, `data/initial_work/geomatch_refineries.py`):
- Extracts region identifiers from merged refinery file column names
- Maps regions to US states using predefined state boundaries
- Calculates coordinate ranges (bounding boxes) for each region:
  - `lat_min`, `lat_max`, `lon_min`, `lon_max`
  - `lat_center`, `lon_center` (geometric centroid)
- Special handling for East Coast (larger bounding box covering multiple states)
- Outputs: 
  - `artifacts/refinery_locations_best.csv` (CSV with coordinates)
  - `artifacts/refinery_locations_best.geojson` (GeoJSON for mapping)

**Note**: All analysis scripts automatically prefer weighted locations if available, falling back to region-based locations for backward compatibility.

## Analysis Phases

### Phase 1: Initial Exploratory Analysis

**Script**: `src/03_exploratory_analysis.py`

**Output Directory**: `reports/initial_exploratory_analysis/`

**Objectives**:
- Sanity checks on data coverage and quality
- Basic descriptive statistics
- Temporal patterns and correlations
- Regional co-movements between utilization and prices

**Key Deliverables**:
1. **Data Sanity Checks** (`fig_data_sanity.png`):
   - Time coverage of refinery data
   - Mean utilization over time
   - Price series over time
   - Distribution of utilization

2. **Correlation Analysis** (`fig_correlation_matrix.png`):
   - Correlation matrix between utilization and prices (RBOB, ULSD, WTI)

3. **Utilization vs. Price** (`fig_utilization_vs_price.png`):
   - Scatter plots and regression analysis
   - OLS regression of RBOB price vs. utilization

**Key Findings**:
- Utilization data coverage: 1985-2025
- Price data coverage: 1986-2025
- Descriptive correlations between refinery utilization and fuel prices

### Phase 2: Weather and Hurricane Event Analysis

**Script**: `src/04_weather_analysis.py`

**Output Directory**: `reports/initial_weather_event_analysis/`

**Objectives**:
- Analyze refinery impacts around hurricane events
- Quantify short-term utilization drops and recovery
- Relate refinery impacts to price movements
- Examine conditional effects by storm intensity
- Case studies of major storms (Harvey, Ida, Katrina)

**Key Deliverables**:

1. **Sanity Visualizations**:
   - `fig_utilization_vs_relweek.png`: Average utilization path around events (±8 weeks)
   - `fig_gross_input_vs_relweek.png`: Average gross input deviation from baseline
   - `fig_price_paths_vs_event.png`: Price response paths (RBOB, WTI, ULSD)

2. **Conditional Analysis**:
   - `fig_utilization_by_intensity.png`: Utilization paths by storm intensity bins

3. **Impact Quantification**:
   - `fig_intensity_vs_util_drop.png`: Scatter plot of max wind speed vs. utilization drop
   - Calculates: baseline utilization, minimum utilization, recovery, drop (pp), recovery (pp)
   - Saves: `artifacts/event_impacts_summary.csv`

4. **Price Relationships**:
   - `fig_price_response_vs_refinery_drop.png`: Scatter plot of utilization drop vs. price changes (ΔRBOB, ΔWTI)

5. **Cross-Variable Analysis**:
   - `fig_pairplot_weather_prices.png`: Pairwise relationships between utilization, storm intensity, and prices

6. **Case Studies**:
   - `fig_case_Harvey.png`, `fig_case_Ida.png`, `fig_case_Katrina.png`: Time series panels for major storms

7. **Summary Reports**:
   - `event_level_summary.md`: Event-level metrics and correlations
   - `corr_weather_utilization.md`: Weather correlation documentation

**Key Findings**:
- Average utilization drop around events
- Recovery patterns (typically within 4 weeks)
- Correlation between storm intensity and utilization drop
- Price response to refinery disruptions
- Regional differences in impact magnitude

### Phase 3: Spatial Storm Distance Analysis

**Script**: `src/05_storm_distance.py`

**Output Directory**: `reports/initial_storm_distance_analysis/`

**Objectives**:
- Visualize refinery locations and hurricane landfalls spatially
- Quantify distance-decay relationships between landfall and refinery impact
- Analyze geographic patterns of vulnerability
- Examine temporal trends in storm exposure
- Model combined effects of intensity and proximity

**Geolocation Method**:
- Uses production-weighted refinery locations from `main_refineries.csv`
- Calculates distances from individual refinery locations (31 Gulf Coast refineries) to storm landfalls
- Provides 4,247 refinery-event pairs for granular distance analysis (vs. 137 with region centers)
- Production-weighted PADD 3 center: 30.07°N, -94.11°W (std: 1.27° lat, 3.44° lon)
- Larger refineries have more influence on weighted center location

**Key Deliverables**:

1. **Spatial Mapping**:
   - `fig_refinery_map.png`: All refinery regions with Gulf Coast highlighted
   - `fig_refinery_map_with_storms.png`: Refineries + hurricane landfall points (2000-2025)

2. **Distance Analysis**:
   - `fig_drop_vs_distance.png`: Utilization drop vs. distance to landfall (with binned averages)
   - Uses individual refinery locations (31 Gulf Coast refineries) for precise distance calculations
   - 4,247 refinery-event pairs provide high granularity for distance-decay analysis

3. **Geographic Patterns**:
   - `fig_geo_util_drop_map.png`: Color-coded map of average drops by region
   - `fig_storm_counts_by_region.png`: Bar chart of landfall frequency by region
   - `fig_storm_frequency_by_decade.png`: Decadal evolution of Gulf Coast hits

4. **Combined Effects**:
   - `fig_heatmap_distance_wind_vs_drop.png`: 2D heatmap of impact by wind speed and distance
   - `fig_drop_vs_wind_by_distance.png`: Interaction plot showing how proximity amplifies intensity effects

5. **Spatial Case Studies**:
   - `fig_case_Harvey_map.png`, `fig_case_Ida_map.png`, `fig_case_Katrina_map.png`: Spatial impact maps with storm tracks and wind circles

6. **Summary**:
   - `storm_effect_summary.md`: Comprehensive statistics including:
     - Overall metrics (mean, median, percentiles)
     - Regional statistics
     - Regression results (R², coefficients)

**Key Findings**:
- Average distance to landfall: ~887 km (median: 867 km) - calculated from individual refinery locations
- Distance range: 250-1,540 km across 4,247 refinery-event pairs
- Average utilization drop: -3.26 percentage points
- Regression shows negative relationship between wind speed and utilization
- Distance has small positive coefficient (larger distance = smaller drop)
- Regional differences: East Coast shows larger average drops than Texas Coast

## Key Utilities

**File**: `src/utils.py`

**Functions**:
- `to_week_fri(dt_series)`: Convert datetime series to Friday week-ending dates
- `build_event_window(event_weeks, k=8)`: Build cartesian product of events × relative weeks (±k weeks)
- `winsorize(series, p=(0.01, 0.99))`: Winsorize series at given percentiles

## Running the Analysis

### Prerequisites

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install pandas numpy matplotlib seaborn openpyxl xlrd netCDF4 xarray pyarrow geopy geopandas shapely statsmodels
```

### Execution Order

The scripts should be run in the following order:

```bash
# 1. Merge raw data files (if not already done)
# Note: These scripts may have been moved or deleted - check data/initial_data_cleaning/

# 2. Load and clean data, create event panel
python src/01_loading_checks.py

# 3. Geospatial matching (if not already done)
python data/initial_work/geomatch_refineries.py

# 4. Initial exploratory analysis
python src/03_exploratory_analysis.py

# 5. Weather and hurricane event analysis
python src/04_weather_analysis.py

# 6. Generate production-weighted refinery locations (run once)
python src/06_refinery_weighted_locations.py

# 7. Spatial storm distance analysis (uses weighted locations automatically)
python src/05_storm_distance.py
```

### Output Organization

All outputs are organized in the `reports/` directory:

- **`reports/initial_exploratory_analysis/`**: Basic data exploration and sanity checks
- **`reports/initial_weather_event_analysis/`**: Hurricane event impacts and price relationships
- **`reports/initial_storm_distance_analysis/`**: Spatial analysis and distance effects

## Data Artifacts

Processed data files are stored in `artifacts/`:

- `prices_clean.parquet`: Cleaned price data (long format)
- `refinery_padd3_weekly.parquet`: Weekly refinery data (long format)
- `event_tape.csv`: Hurricane event metadata
- `panel_refinery_prices.csv`: Event panel with ±8-week windows
- `event_impacts_summary.csv`: Per-event impact metrics
- `hurricane_tracks.csv`: Full hurricane track data (extracted from IBTrACS)
- `refinery_locations_weighted.csv`: Production-weighted PADD centers (preferred)
- `main_refineries_geocoded.csv`: Individual refinery locations with coordinates
- `refinery_locations_best.csv`: Region-level coordinate ranges (fallback)
- `refinery_locations_best.geojson`: GeoJSON representation of regions

## Methodology Notes

### Event Identification

- **Landfall Definition**: Point in storm track closest to key Gulf Coast cities (Houston, Port Arthur, New Orleans)
- **Max Wind**: Maximum wind speed within ±24h of landfall
- **Event Week**: Friday week-ending date containing landfall

### Distance Calculation

- **Method**: Haversine formula for great-circle distance
- **Units**: Kilometers
- **Reference Points**: 
  - **Primary**: Individual refinery locations (31 Gulf Coast refineries) to storm landfall points
  - **Fallback**: Production-weighted PADD centers to storm landfall points
  - **Legacy**: Region-level bounding box centers (if weighted locations unavailable)
- **Production Weighting**: PADD centers are weighted by production capacity, so larger refineries have more influence on the center location
- **Granularity**: Distance analysis uses individual refinery-event pairs (4,247 pairs = 31 refineries × 137 events) for precise distance-decay relationships

### Temporal Alignment

- **Frequency**: All data converted to weekly (W-FRI) frequency
- **Event Windows**: ±8 weeks relative to landfall (week 0 = event week)
- **Baseline**: Weeks -8 to -3 (pre-event)
- **Impact Window**: Weeks -2 to +2 (immediate impact)
- **Recovery Window**: Week +4 (recovery measure)

### Statistical Methods

- **Descriptive Statistics**: Mean, median, percentiles
- **Correlation Analysis**: Pearson correlations
- **Regression**: OLS regression with region dummies
- **Visualization**: Matplotlib and Seaborn for plots

## Key Insights

1. **Distance Decay**: Refinery impacts decrease with distance from landfall, but effects can extend hundreds of kilometers
2. **Intensity Matters**: Stronger storms (>64 kt) show non-linear (roughly double) effects on utilization
3. **Price Response**: Refinery disruptions correlate with price increases, particularly for RBOB and ULSD
4. **Regional Variation**: Texas and Louisiana typically show larger average utilization drops than other regions
5. **Recovery**: Most refineries recover within 4 weeks, though severe storms may take longer
6. **Temporal Trends**: Notable increase in high-intensity Gulf events post-2010

## Limitations and Future Work

### Current Limitations

1. **Regional Aggregation**: Refinery utilization data is aggregated at PADD3/region level, not individual facilities
2. **Geolocation**: 
   - **Improved**: Now uses individual refinery locations (31 Gulf Coast refineries) for distance calculations
   - **Remaining**: Some refinery locations are geocoded from city names, which may have minor inaccuracies
   - **Fallback**: Region-level bounding boxes still available for backward compatibility
3. **Weather Variables**: Limited to storm intensity at landfall; no wind-hour sums or surge proxies
4. **Causality**: Correlations are descriptive; causal identification would require additional methods

### Potential Extensions

1. **Physical Exposure Variables**: 
   - Wind-hour sums (duration of exposure)
   - Storm surge proxies
   - Precipitation impacts

2. **Advanced Modeling**:
   - Panel regression with fixed effects
   - Local projection models for dynamic effects
   - Difference-in-differences with control regions

3. **Facility-Level Analysis**:
   - Individual refinery locations and characteristics
   - Capacity and production type effects
   - Infrastructure resilience factors

4. **Extended Time Periods**:
   - Pre-2000 analysis (if data available)
   - Climate change trends
   - Seasonal patterns

## Contact and Attribution

This analysis was conducted as part of a research project on hurricane impacts on energy infrastructure. For questions or data access, please refer to the original data sources:

- IBTrACS: https://www.ncei.noaa.gov/products/international-best-track-archive
- HURDAT2: https://www.nhc.noaa.gov/data/hurdat/
- EIA (Energy Information Administration) for price and refinery data

---

**Last Updated**: 2025-11-04

**Analysis Period**: 2000-2025

**Data Sources**: IBTrACS, HURDAT2, EIA, proprietary refinery data

