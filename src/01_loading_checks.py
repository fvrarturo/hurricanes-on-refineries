#!/usr/bin/env python3
"""
Lightweight data loading and sanity checks.
Loads prices, refineries, and hurricanes, then saves cleaned versions.
"""
import pandas as pd
import numpy as np
import xarray as xr
import matplotlib.pyplot as plt
from pathlib import Path
import math
import sys

# Add src to path for utils
sys.path.insert(0, str(Path(__file__).parent))
from utils import to_week_fri

# Paths
DATA_DIR = Path(__file__).parent.parent / "data"
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
QA_REPORTS_DIR = Path(__file__).parent.parent / "reports" / "initial_data_loading"
QA_REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Names of the products
PRODUCTS_MAP = {
    "crude_oil.csv": "Crude Oil",
    "conv_gasoline.csv": "Conv. Gasoline",
    "diesel.csv": "LS Diesel",
    "kerosene.csv": "Kerosene",
    "heating_oil.csv": "Heating Oil",
    "propane.csv": "Propane"
}

def normalize_label(label):
    return str(label).strip().strip('"').strip("'")

print("=" * 80)
print("DATA LOADING AND CLEANING")
print("=" * 80)

# ============================================================================
# 2.1 Prices
# ============================================================================
print("\n2.1 Loading and cleaning prices...")

def load_split_price_files(prices_dir: Path) -> pd.DataFrame:
    """Load price data from multiple per-product CSV files."""
    price_frames = []
    split_files = sorted(
        f for f in prices_dir.glob("*.csv")
        if f.name not in {"prices_merged.csv", "all_prices_combined.csv"}
    )
    
    if not split_files:
        return pd.DataFrame(columns=["date", "product", "price"])
    
    for csv_file in split_files:
        try:
            df = pd.read_csv(csv_file)
        except Exception as exc:
            print(f"    Warning: could not read {csv_file.name}: {exc}")
            continue
        
        # Normalize column headers and locate the date column
        df.columns = [normalize_label(c) for c in df.columns]
        date_cols = [c for c in df.columns if c.lower() == "date"]
        if not date_cols:
            print(f"    Warning: no Date column found in {csv_file.name}, skipping")
            continue
        
        date_col = date_cols[0]
        df = df.rename(columns={date_col: "date"})
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df = df.dropna(subset=["date"])
        
        value_cols = [
            c for c in df.columns
            if c != "date" and "empty" not in c.lower()
        ]
        if not value_cols:
            print(f"    Warning: no usable price columns in {csv_file.name}, skipping")
            continue
        
        product_prefix = PRODUCTS_MAP.get(
            csv_file.name,
            normalize_label(csv_file.stem.replace("_", " ").title())
        )
        renamed_cols = {
            col: f"{product_prefix} - {normalize_label(col)}"
            for col in value_cols
        }
        df = df.rename(columns=renamed_cols)
        value_cols_renamed = list(renamed_cols.values())
        
        tidy = df.melt(
            id_vars=["date"],
            value_vars=value_cols_renamed,
            var_name="product",
            value_name="price"
        )
        tidy["source_file"] = csv_file.name
        price_frames.append(tidy)
    
    if price_frames:
        return pd.concat(price_frames, ignore_index=True)
    return pd.DataFrame(columns=["date", "product", "price"])


# Try to load merged prices file first, then fallback to combined file, else split files
prices_path = DATA_DIR / "Prices" / "prices_merged.csv"
combined_path = DATA_DIR / "Prices" / "all_prices_combined.csv"
prices_dir = DATA_DIR / "Prices"

if prices_path.exists():
    print("  Loading from prices_merged.csv...")
    prices_wide = pd.read_csv(prices_path)
    prices_wide["date"] = pd.to_datetime(prices_wide["date"], errors='coerce')
    
    # Melt to long format: date, product, price
    price_cols = [c for c in prices_wide.columns if c != "date"]
    prices = prices_wide.melt(
        id_vars=["date"],
        value_vars=price_cols,
        var_name="product",
        value_name="price"
    )
elif combined_path.exists():
    print("  Loading from all_prices_combined.csv...")
    # Read the combined file (skip first 2 header rows)
    prices_wide = pd.read_csv(combined_path, skiprows=2)
    prices_wide["date"] = pd.to_datetime(prices_wide["Date"], errors='coerce')
    prices_wide = prices_wide.drop(columns=["Date"])
    
    # Filter out unnamed columns and product identifier columns
    price_cols = [c for c in prices_wide.columns 
                  if not c.startswith("Unnamed") and c != "product"]
    
    # Melt to long format
    prices = prices_wide.melt(
        id_vars=["date"],
        value_vars=price_cols,
        var_name="product",
        value_name="price"
    )
else:
    print("  Loading split price CSV files...")
    prices = load_split_price_files(prices_dir)
    if prices.empty:
        print("  Error: No price files found under split configuration")
        prices = pd.DataFrame(columns=["date", "product", "price"])

if "source_file" not in prices.columns:
    prices["source_file"] = None

if "product" not in prices.columns:
    prices["product"] = None

if len(prices) > 0:
    # Convert price to numeric and filter valid values
    prices["price"] = pd.to_numeric(prices["price"], errors='coerce')
    prices = prices.dropna(subset=["date", "price"])
    prices = prices[prices["price"].between(0, 1000)]
    prices = prices.sort_values(["product", "date"])
    
    # QA checks
    print(f"  Total rows: {len(prices)}")
    print(f"  Date range: {prices['date'].min()} to {prices['date'].max()}")
    print(f"  Products: {sorted(prices['product'].unique())}...")
    print(f"  Missing values: {prices['price'].isna().sum()}")
    
    # Save clean version
    prices.to_parquet(ARTIFACTS_DIR / "prices_clean.parquet", index=False)
    print(f"  Saved to: {ARTIFACTS_DIR / 'prices_clean.parquet'}")

    # === Plot all price time series with crude oil on left y-axis, others on right ===
    print("  Plotting all price series (crude on left axis, others on right)...")
    import itertools

    # Get a list of unique (source_file, product) pairs to build color and label mapping
    unique_product_tuples = (
        prices[["source_file", "product"]]
        .drop_duplicates()
        .sort_values(["source_file", "product"])
        .reset_index(drop=True)
    )

    # Generate a list of distinguishable colors using matplotlib's tab10 or tab20
    base_colors = plt.get_cmap("tab10").colors
    color_cycler = itertools.cycle(base_colors)
    product_tuple_to_color = {}

    # Build mapping from (source_file, product) -> color
    for tup in unique_product_tuples.itertuples(index=False):
        product_tuple_to_color[(tup.source_file, tup.product)] = next(color_cycler)

    # Build product display name using PRODUCTS_MAP[filename] + " - " + column
    def product_display_name(source_file, product_label):
        # Map to clean file name (remove extension only)
        if source_file is None or pd.isna(source_file):
            base = "Unknown File"
        else:
            base = PRODUCTS_MAP.get(source_file, source_file.replace(".csv", ""))
        return f"{base} - {product_label}"

    # Heuristic: crude oil products are ones whose normalized name includes 'crude'
    def is_crude(product_label):
        label = str(product_label).lower()
        return ("crude" in label) or ("wti" in label) or ("brent" in label)
    
    # Separate tuples for crude and other products
    crude_tuples = []
    other_tuples = []
    for tup in unique_product_tuples.itertuples(index=False):
        if is_crude(tup.product):
            crude_tuples.append(tup)
        else:
            other_tuples.append(tup)
    
    plt.figure(figsize=(15, 7))
    ax = plt.gca()
    ax_right = ax.twinx()

    # Plot crude oil products on left axis
    for tup in crude_tuples:
        mask = (
            (prices["source_file"] == tup.source_file) &
            (prices["product"] == tup.product)
        )
        line_label = product_display_name(tup.source_file, tup.product)
        ax.plot(
            prices.loc[mask, "date"],
            prices.loc[mask, "price"],
            label=line_label,
            color=product_tuple_to_color[(tup.source_file, tup.product)],
            linewidth=1.8,
            alpha=0.95
        )
    
    # Plot other products on right axis
    for tup in other_tuples:
        mask = (
            (prices["source_file"] == tup.source_file) &
            (prices["product"] == tup.product)
        )
        line_label = product_display_name(tup.source_file, tup.product)
        ax_right.plot(
            prices.loc[mask, "date"],
            prices.loc[mask, "price"],
            label=line_label,
            color=product_tuple_to_color[(tup.source_file, tup.product)],
            linewidth=1.8,
            linestyle="dashed"  # visually distinguish
        )
    
    # Compose legends for both axes, merge into one
    handles_l, labels_l = ax.get_legend_handles_labels()
    handles_r, labels_r = ax_right.get_legend_handles_labels()
    handles = handles_l + handles_r
    labels = labels_l + labels_r

    ax.set_xlabel("Date")
    ax.set_ylabel("Crude Oil Price")
    ax_right.set_ylabel("Other Product Prices")
    plt.title("All Products Price Time Series (Crude Left, Others Right)")
    ax.legend(handles, labels, loc="best", fontsize=9)
    plt.tight_layout()
    multi_plot_path = QA_REPORTS_DIR / "all_products_prices_timeseries.png"
    plt.savefig(multi_plot_path)
    plt.close()
    print(f"  Saved combined price series plot to {multi_plot_path}")

# ============================================================================
# 2.2 Refineries
# ============================================================================
print("\n2.2 Loading and cleaning refineries...")

# Prefer Refinery_Region level data if available (more granular)
region_data_path = ARTIFACTS_DIR / "refinery_regions_weekly.parquet"
legacy_padd3_path = ARTIFACTS_DIR / "refinery_padd3_weekly.parquet"

if region_data_path.exists():
    print("  Using Refinery_Region level data (granular)...")
    refin_w = pd.read_parquet(region_data_path)
    
    # Rename Refinery_Region to region for consistency, and add padd column
    refin_w = refin_w.rename(columns={'Refinery_Region': 'region'})
    
    # Add PADD number based on region name (for backward compatibility)
    # Load main_refineries to get PADD mapping
    main_refineries_path = ARTIFACTS_DIR / "main_refineries.csv"
    if main_refineries_path.exists():
        main_refineries = pd.read_csv(main_refineries_path)
        region_to_padd = dict(zip(main_refineries['Refinery_Region'], main_refineries['PADD_N']))
        refin_w['padd'] = refin_w['region'].map(region_to_padd)
        # Convert to string format for consistency
        refin_w['padd'] = 'PADD' + refin_w['padd'].astype(str)
    else:
        # Fallback: extract PADD from region name
        refin_w['padd'] = refin_w['region'].apply(
            lambda x: 'PADD3' if 'PADD 3' in str(x) or 'Gulf Coast' in str(x) 
                     else 'PADD1' if 'PADD 1' in str(x) or 'East Coast' in str(x)
                     else 'PADD2' if 'PADD 2' in str(x) or 'Midwest' in str(x)
                     else 'PADD4' if 'PADD 4' in str(x) or 'Rocky' in str(x)
                     else 'PADD5' if 'PADD 5' in str(x) or 'West Coast' in str(x)
                     else None
        )
    
    print(f"  Total rows: {len(refin_w)}")
    print(f"  Date range: {refin_w['date'].min()} to {refin_w['date'].max()}")
    print(f"  Metrics: {sorted(refin_w['metric'].unique())}")
    print(f"  Regions: {refin_w['region'].nunique()} unique Refinery_Regions")
    print(f"  PADDs: {sorted(refin_w['padd'].dropna().unique())}")
    
    # Save in both formats for backward compatibility
    refin_w.to_parquet(ARTIFACTS_DIR / "refinery_regions_weekly.parquet", index=False)
    print(f"  Saved to: {ARTIFACTS_DIR / 'refinery_regions_weekly.parquet'}")
    
    # Also create PADD3-only version for backward compatibility (Gulf Coast regions)
    refin_padd3 = refin_w[refin_w['padd'] == 'PADD3'].copy()
    if len(refin_padd3) > 0:
        # Aggregate to PADD3 level (for regions that are sub-regions of PADD3)
        refin_padd3_agg = refin_padd3.groupby(['date', 'metric'])['value'].mean().reset_index()
        refin_padd3_agg['padd'] = 'PADD3'
        refin_padd3_agg = refin_padd3_agg[['date', 'metric', 'padd', 'value']]
        refin_padd3_agg.to_parquet(legacy_padd3_path, index=False)
        print(f"  Also saved aggregated PADD3 data to: {legacy_padd3_path}")
    
elif legacy_padd3_path.exists():
    print("  Using legacy PADD3 aggregated data...")
    refin_w = pd.read_parquet(legacy_padd3_path)
    refin_w['region'] = 'Gulf Coast (PADD 3)'  # Default region for backward compatibility
    print(f"  Total rows: {len(refin_w)}")
    print(f"  Date range: {refin_w['date'].min()} to {refin_w['date'].max()}")
else:
    # Fallback: try to load from merged CSV (legacy method)
    refineries_path = DATA_DIR / "Refineries" / "refineries_merged.csv"
    if refineries_path.exists():
        print("  Using legacy merged CSV file...")
        refin_wide = pd.read_csv(refineries_path)
        refin_wide["date"] = pd.to_datetime(refin_wide["date"], errors='coerce')
        
        # Extract PADD3 columns only (Gulf Coast)
        padd3_cols = [c for c in refin_wide.columns if "PADD3" in c and c != "date"]
        
        all_refin_data = []
        
        # Process each PADD3 column
        for col in padd3_cols:
            # Extract metric name from column (format: PADD3_MetricName)
            parts = col.split("_", 1)
            if len(parts) == 2:
                metric_name = parts[1]
                
                temp = refin_wide[["date", col]].copy()
                temp = temp.rename(columns={col: "value"})
                temp["metric"] = metric_name
                temp["padd"] = "PADD3"
                temp["value"] = pd.to_numeric(temp["value"], errors='coerce')
                temp = temp.dropna(subset=["date", "value"])
                
                if len(temp) > 0:
                    all_refin_data.append(temp[["date", "metric", "padd", "value"]])
        
        if all_refin_data:
            refin = pd.concat(all_refin_data, ignore_index=True)
            refin = refin.sort_values(["metric", "date"])
            
            # Remove duplicate dates (keep first occurrence)
            refin = refin.drop_duplicates(subset=["date", "metric", "padd"], keep="first")
            
            # Create weekly version (Friday week-ending) by forward-filling
            refin_w = (refin.set_index("date")
                          .groupby(["metric", "padd"])["value"]
                          .apply(lambda s: s.resample("W-FRI").ffill())
                          .reset_index())
            
            refin_w['region'] = 'Gulf Coast (PADD 3)'  # Default region
            
            print(f"  Total rows: {len(refin_w)}")
            print(f"  Date range: {refin_w['date'].min()} to {refin_w['date'].max()}")
            print(f"  Metrics: {sorted(refin_w['metric'].unique())}")
            
            refin_w.to_parquet(legacy_padd3_path, index=False)
            print(f"  Saved to: {legacy_padd3_path}")
        else:
            print("  Error: No PADD3 data found")
            refin_w = pd.DataFrame(columns=["date", "metric", "padd", "value", "region"])
    else:
        print(f"  Error: No refinery data files found")
        print(f"  Expected: {region_data_path} or {legacy_padd3_path} or {refineries_path}")
        print(f"  Please run src/07_parse_refinery_regions.py first")
        refin_w = pd.DataFrame(columns=["date", "metric", "padd", "value", "region"])

# ============================================================================
# 2.3 Hurricanes (IBTrACS - Option B)
# ============================================================================
print("\n2.3 Loading and processing hurricanes (IBTrACS)...")

ibtracs_path = DATA_DIR / "Hurricanes" / "IBTracs_since1980"
if ibtracs_path.exists():
    ds = xr.open_dataset(ibtracs_path)
    
    # Filter to North Atlantic basin
    # Basin is a 2D array (storm, date_time), check if any timepoint is NA
    storms = []
    for i in range(len(ds.storm)):
        # Check if storm has any NA basin observations
        basin_vals = ds["basin"].values[i, :]
        is_na_basin = False
        for b in basin_vals:
            if isinstance(b, bytes):
                if b == b"NA":
                    is_na_basin = True
                    break
            elif isinstance(b, str):
                if b == "NA":
                    is_na_basin = True
                    break
        
        if not is_na_basin:
            continue
        
        # Get storm metadata
        storm_id_val = ds["sid"].values[i]
        storm_id = storm_id_val.decode('utf-8') if isinstance(storm_id_val, bytes) else str(storm_id_val)
        
        name_val = ds["name"].values[i]
        name = name_val.decode('utf-8') if isinstance(name_val, bytes) else str(name_val)
        
        season = int(ds["season"].values[i])
        
        # Get USA track data
        usa_lat = ds["usa_lat"].values[i, :]
        usa_lon = ds["usa_lon"].values[i, :]
        usa_wind = ds["usa_wind"].values[i, :]
        usa_status = ds["usa_status"].values[i, :]
        iso_time = ds["iso_time"].values[i, :]
        
        # Filter valid observations (not NaN)
        valid_mask = ~np.isnan(usa_lat) & ~np.isnan(usa_lon)
        
        if not valid_mask.any():
            continue
        
        # Convert iso_time - handle both string and bytes formats
        time_vals = []
        for t in iso_time[valid_mask]:
            if isinstance(t, bytes):
                time_vals.append(t.decode('utf-8'))
            else:
                time_vals.append(str(t))
        
        # Convert to DataFrame
        storm_data = pd.DataFrame({
            "storm_id": storm_id,
            "name": name,
            "season": season,
            "time": pd.to_datetime(time_vals, errors='coerce'),
            "lat": usa_lat[valid_mask],
            "lon": usa_lon[valid_mask],
            "wind_kt": usa_wind[valid_mask],
            "status": [s.decode('utf-8') if isinstance(s, bytes) else str(s) 
                      for s in usa_status[valid_mask]]
        })
        
        storm_data = storm_data.dropna(subset=["time", "lat", "lon"])
        
        if len(storm_data) > 0:
            storms.append(storm_data)
    
    ds.close()
    
    # Combine all storms
    if storms:
        hurricanes = pd.concat(storms, ignore_index=True)
        
        # Gulf box: lat 18-32N, lon -98 to -80 (W is negative)
        gulf_box_lat = (18, 32)
        gulf_box_lon = (-98, -80)
        
        # Filter to Gulf box and TS/HU status
        hurricanes["in_gulf_box"] = (
            (hurricanes["lat"] >= gulf_box_lat[0]) & 
            (hurricanes["lat"] <= gulf_box_lat[1]) &
            (hurricanes["lon"] >= gulf_box_lon[0]) & 
            (hurricanes["lon"] <= gulf_box_lon[1])
        )
        
        hurricanes["is_tropical"] = hurricanes["status"].str.contains("TS|HU|TY|ST", na=False, regex=True)
        
        # Create event candidates: storms with observations in Gulf box and tropical status
        gulf_storms = hurricanes[
            hurricanes["in_gulf_box"] & hurricanes["is_tropical"]
        ]["storm_id"].unique()
        
        # For each storm, find landfall (minimum distance to key cities)
        # Key cities: Houston (29.76N, -95.37W), Port Arthur (29.90N, -93.93W), New Orleans (29.95N, -90.07W)
        key_cities = [
            ("Houston", 29.76, -95.37),
            ("Port_Arthur", 29.90, -93.93),
            ("New_Orleans", 29.95, -90.07)
        ]
        
        events = []
        for storm_id in gulf_storms:
            storm_data = hurricanes[hurricanes["storm_id"] == storm_id].copy()
            storm_data = storm_data[storm_data["is_tropical"]].sort_values("time")
            
            if len(storm_data) == 0:
                continue
            
            # Find closest point to any key city
            min_dist = np.inf
            landfall_idx = 0
            landfall_city = "Unknown"
            
            for city_name, city_lat, city_lon in key_cities:
                # Haversine distance (simplified)
                distances = np.sqrt(
                    (storm_data["lat"] - city_lat)**2 + 
                    (storm_data["lon"] - city_lon)**2
                )
                idx = distances.idxmin()
                dist = distances.loc[idx]
                
                if dist < min_dist:
                    min_dist = dist
                    landfall_idx = idx
                    landfall_city = city_name
            
            landfall_ts = storm_data.loc[landfall_idx, "time"]
            landfall_lat = storm_data.loc[landfall_idx, "lat"]
            landfall_lon = storm_data.loc[landfall_idx, "lon"]
            
            # Max wind within ±24h of landfall
            time_window = storm_data[
                (storm_data["time"] >= landfall_ts - pd.Timedelta(hours=24)) &
                (storm_data["time"] <= landfall_ts + pd.Timedelta(hours=24))
            ]
            max_wind_kt = time_window["wind_kt"].max() if len(time_window) > 0 else storm_data["wind_kt"].max()
            
            # Approximate site
            if "TX" in landfall_city or "Houston" in landfall_city or "Port_Arthur" in landfall_city:
                approx_site = "TX"
            elif "New_Orleans" in landfall_city or landfall_lon > -91:
                approx_site = "LA"
            else:
                approx_site = "MS-AL"
            
            events.append({
                "storm_id": storm_id,
                "name": storm_data.iloc[0]["name"],
                "landfall_ts": landfall_ts,
                "landfall_date": landfall_ts.date(),
                "max_wind_kt": max_wind_kt,
                "approx_site": approx_site,
                "in_gulf_box": True
            })
        
        event_tape = pd.DataFrame(events)
        
        if len(event_tape) > 0:
            # Convert to UTC and create event_week
            event_tape["landfall_ts"] = pd.to_datetime(event_tape["landfall_ts"]).dt.tz_localize("UTC")
            event_tape["landfall_date"] = pd.to_datetime(event_tape["landfall_date"])
            event_tape["event_week"] = to_week_fri(event_tape["landfall_ts"])
            
            print(f"  Total storms in dataset: {len(hurricanes['storm_id'].unique())}")
            print(f"  Gulf-impact events: {len(event_tape)}")
            print(f"  Date range: {event_tape['landfall_ts'].min()} to {event_tape['landfall_ts'].max()}")
            print(f"  Sample events:")
            print(event_tape[["name", "landfall_date", "max_wind_kt", "approx_site"]].head())
            
            event_tape.to_csv(ARTIFACTS_DIR / "event_tape.csv", index=False)
            print(f"  Saved to: {ARTIFACTS_DIR / 'event_tape.csv'}")
        else:
            print("  Warning: No events found matching criteria")
            event_tape = pd.DataFrame(columns=["storm_id", "name", "landfall_ts", "landfall_date", 
                                             "max_wind_kt", "approx_site", "in_gulf_box", "event_week"])
    else:
        print("  Error: No storm data extracted")
        event_tape = pd.DataFrame(columns=["storm_id", "name", "landfall_ts", "landfall_date", 
                                         "max_wind_kt", "approx_site", "in_gulf_box", "event_week"])
else:
    print(f"  Error: IBTrACS file not found at {ibtracs_path}")
    event_tape = pd.DataFrame(columns=["storm_id", "name", "landfall_ts", "landfall_date", 
                                     "max_wind_kt", "approx_site", "in_gulf_box", "event_week"])

# ============================================================================
# 3) Time alignment & simple panels
# ============================================================================
print("\n" + "=" * 80)
print("TIME ALIGNMENT AND PANEL CREATION")
print("=" * 80)

# 3.1 Weekly aggregation
print("\n3.1 Converting prices to weekly (W-FRI)...")
prices_w = (prices.set_index("date")
                  .groupby("product")["price"]
                  .apply(lambda s: s.resample("W-FRI").mean())
                  .reset_index()
                  .rename(columns={"date": "week"}))

if len(prices_w) > 0:
    prices_weekly_wide = prices_w.pivot(index="week", columns="product", values="price").reset_index()
    prices_weekly_wide.to_parquet(ARTIFACTS_DIR / "prices_weekly_wide.parquet", index=False)
    print(f"  Saved weekly price matrix to: {ARTIFACTS_DIR / 'prices_weekly_wide.parquet'}")

print(f"  Price weeks: {len(prices_w)} rows")

# 3.2 Build ±8-week window panel
print("\n3.2 Building event window panel...")

if len(event_tape) > 0:
    # Create event window
    from utils import build_event_window
    
    event_weeks = event_tape.set_index("storm_id")["event_week"]
    panel = build_event_window(event_weeks, k=8)
    
    # Rename event_id to storm_id and add event_week
    panel = panel.rename(columns={"event_id": "storm_id"})
    panel = panel.merge(event_tape[["storm_id", "event_week"]].set_index("storm_id"), 
                       left_on="storm_id", right_index=True, how="left")
    panel = panel.reset_index(drop=True)
    
    # Join refinery data (Op_Util_Rate and Gross_Input)
    # Keep Refinery_Region granularity whenever available
    
    # Filter to Gulf Coast regions (PADD3)
    refin_padd3 = refin_w[refin_w["padd"] == "PADD3"].copy() if "padd" in refin_w.columns else refin_w.copy()
    has_region_detail = "region" in refin_padd3.columns and refin_padd3["region"].nunique() > 1
    
    if has_region_detail:
        # Prepare region-level utilization
        refin_util = (refin_padd3[refin_padd3["metric"] == "Op_Util_Rate"]
                                 .groupby(["date", "region"])["value"]
                                 .mean()
                                 .reset_index()
                                 .rename(columns={"value": "op_util_rate"}))
        
        refin_input = (refin_padd3[refin_padd3["metric"] == "Gross_Input"]
                                  .groupby(["date", "region"])["value"]
                                  .mean()
                                  .reset_index()
                                  .rename(columns={"value": "gross_input"}))
        
        regions = sorted(refin_util["region"].unique())
        region_df = pd.DataFrame({"region": regions})
        panel["_tmp_key"] = 1
        region_df["_tmp_key"] = 1
        panel = panel.merge(region_df, on="_tmp_key", how="left").drop(columns="_tmp_key")
        
        refin_util = refin_util.rename(columns={"date": "week"})
        refin_input = refin_input.rename(columns={"date": "week"})
        
        panel = panel.merge(refin_util, on=["week", "region"], how="left")
        panel = panel.merge(refin_input, on=["week", "region"], how="left")
    else:
        # Fallback to Gulf-wide aggregation
        refin_util = (refin_padd3[refin_padd3["metric"] == "Op_Util_Rate"][["date", "value"]]
                                      .rename(columns={"value": "op_util_rate"}))
        refin_input = (refin_padd3[refin_padd3["metric"] == "Gross_Input"][["date", "value"]]
                                        .rename(columns={"value": "gross_input"}))
        
        panel = panel.merge(refin_util, left_on="week", right_on="date", how="left").drop(columns=["date"])
        panel = panel.merge(refin_input, left_on="week", right_on="date", how="left").drop(columns=["date"])
        panel["region"] = "Gulf Coast (PADD3)"
    
    # Join prices (WTI, RBOB, ULSD) using keyword matches and keep additional series available via parquet
    prices_w["product_clean"] = prices_w["product"].str.replace("_", " ").str.lower()
    
    def merge_price_keyword(panel_df, prices_df, keywords, column_name):
        mask = prices_df["product_clean"].str.contains(keywords, na=False, regex=True)
        series = prices_df[mask]
        if len(series) == 0:
            panel_df[column_name] = np.nan
            return panel_df
        series = series.groupby("week")["price"].first().reset_index()
        series = series.rename(columns={"price": column_name})
        return panel_df.merge(series, on="week", how="left")
    
    panel = merge_price_keyword(panel, prices_w, "crude|wti|cushing|oklahoma", "price_wti")
    panel = merge_price_keyword(panel, prices_w, "gasoline|rbob|regular", "price_rbob")
    panel = merge_price_keyword(panel, prices_w, "diesel|ulsd|heating", "price_ulsd")
    
    # Add event metadata (name and max_wind_kt)
    event_meta = event_tape[["storm_id", "name", "max_wind_kt"]].set_index("storm_id")
    panel = panel.merge(event_meta, left_on="storm_id", right_index=True, how="left")
    
    # Reorder columns
    panel = panel[["storm_id", "name", "region", "event_week", "rel_week", "week", 
                   "op_util_rate", "gross_input", "price_wti", "price_rbob", 
                   "price_ulsd", "max_wind_kt"]]
    
    print(f"  Panel rows: {len(panel)}")
    print(f"  Events: {panel['storm_id'].nunique()}")
    
    panel.to_csv(ARTIFACTS_DIR / "panel_refinery_prices.csv", index=False)
    print(f"  Saved to: {ARTIFACTS_DIR / 'panel_refinery_prices.csv'}")
else:
    print("  Warning: No events available, skipping panel creation")

print("\n" + "=" * 80)
print("LOADING COMPLETE")
print("=" * 80)
