#!/usr/bin/env python3
"""
Weather and hurricane event analysis linking storms to refinery impacts.
Implements the analysis outlined in 04_analysis_weather.md
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
import sys

# Add src to path for utils
sys.path.insert(0, str(Path(__file__).parent))
from utils import build_event_window

# Paths
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REPORTS_DIR = Path(__file__).parent.parent / "reports" / "initial_weather_event_analysis"
DATA_DIR = Path(__file__).parent.parent / "data"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 80)
print("WEATHER AND HURRICANE EVENT ANALYSIS")
print("=" * 80)

# ============================================================================
# Step 1: Load and inspect inputs
# ============================================================================
print("\n1. Loading data...")

# Load event tape
event_tape = pd.read_csv(ARTIFACTS_DIR / "event_tape.csv")
event_tape["landfall_date"] = pd.to_datetime(event_tape["landfall_date"])
event_tape["event_week"] = pd.to_datetime(event_tape["event_week"])

# Load refinery data at Refinery_Region level
refinery_weekly = pd.read_parquet(ARTIFACTS_DIR / "refinery_regions_weekly.parquet")
refinery_weekly["date"] = pd.to_datetime(refinery_weekly["date"])

# Filter to Gulf Coast regions (PADD 3) for hurricane analysis
refinery_weekly = refinery_weekly[refinery_weekly["padd"] == "PADD3"].copy()
print(f"  Loaded {refinery_weekly['region'].nunique()} Gulf Coast Refinery_Regions")

# Load prices
prices = pd.read_parquet(ARTIFACTS_DIR / "prices_clean.parquet")
prices["date"] = pd.to_datetime(prices["date"])

# Filter to 2000-2025 for focus period
start_date = pd.Timestamp("2000-01-01")
end_date = pd.Timestamp("2025-12-31")

event_tape_clean = event_tape[
    (event_tape["landfall_date"] >= start_date) & 
    (event_tape["landfall_date"] <= end_date)
].copy()

refinery_clean = refinery_weekly[
    (refinery_weekly["date"] >= start_date) & 
    (refinery_weekly["date"] <= end_date)
].copy()

prices_clean = prices[
    (prices["date"] >= start_date) & 
    (prices["date"] <= end_date)
].copy()

# Convert prices to weekly FIRST (W-FRI)
from utils import to_week_fri
prices_weekly = prices_clean.copy()
prices_weekly["week"] = to_week_fri(prices_weekly["date"])
# Normalize to midnight for consistent merging
prices_weekly["week"] = pd.to_datetime(prices_weekly["week"].dt.date)

# Create price wide format (weekly) using standardized categories when available
prices_grouped = prices_weekly.groupby(["week", "product"])["price"].mean().reset_index()
prices_wide = prices_grouped.pivot(index="week", columns="product", values="price").reset_index()
price_columns = [col for col in prices_wide.columns if col != "week"]

# Create utilization data (normalize dates to midnight) - keep region-level granularity
util_data_raw = refinery_clean[refinery_clean["metric"] == "Op_Util_Rate"].copy()
util_data_raw["week"] = pd.to_datetime(util_data_raw["date"].dt.date)
util_data_raw = (util_data_raw.rename(columns={"value": "op_util_rate"})
                              .groupby(["week", "region"])["op_util_rate"]
                              .mean()
                              .reset_index())

# Create gross input data (normalize dates to midnight) - keep region-level granularity
input_data_raw = refinery_clean[refinery_clean["metric"] == "Gross_Input"].copy()
input_data_raw["week"] = pd.to_datetime(input_data_raw["date"].dt.date)
input_data_raw = (input_data_raw.rename(columns={"value": "gross_input"})
                               .groupby(["week", "region"])["gross_input"]
                               .mean()
                               .reset_index())

# Build panel from event tape
from utils import build_event_window

event_weeks = event_tape_clean.set_index("storm_id")["event_week"]
panel = build_event_window(event_weeks, k=8)
panel = panel.rename(columns={"event_id": "storm_id"})

# Convert panel weeks to W-FRI and normalize to midnight
panel["week"] = to_week_fri(panel["week"])
panel["week"] = pd.to_datetime(panel["week"].dt.date)

panel = panel.merge(event_tape_clean[["storm_id", "name", "max_wind_kt"]].set_index("storm_id"), 
                   left_on="storm_id", right_index=True, how="left")
panel = panel.reset_index(drop=True)

# Join refinery data - use aggregated for panel (backward compatibility)
# Region-level analysis will be done separately
# Expand panel so every storm-week includes each Refinery_Region
regions = sorted(util_data_raw["region"].dropna().unique())
region_df = pd.DataFrame({"region": regions})
panel["_tmp_key"] = 1
region_df["_tmp_key"] = 1
panel = panel.merge(region_df, on="_tmp_key", how="left").drop(columns="_tmp_key")

# Join region-level utilization and gross input
panel = panel.merge(util_data_raw, on=["week", "region"], how="left")
panel = panel.merge(input_data_raw, on=["week", "region"], how="left")

# Join prices - merge all product series
panel = panel.merge(prices_wide[["week"] + price_columns], on="week", how="left")

# Add event_week
panel = panel.merge(event_tape_clean[["storm_id", "event_week"]].set_index("storm_id"), 
                   left_on="storm_id", right_index=True, how="left")
panel = panel.reset_index(drop=True)

# Track which price columns survived the merge
price_columns_panel = [col for col in price_columns if col in panel.columns]
price_cols = price_columns_panel.copy()

# Save updated panel
panel.to_csv(ARTIFACTS_DIR / "panel_refinery_prices.csv", index=False)

panel_clean = panel.copy()

# Check if hurricane tracks file exists, if not extract from IBTrACS
tracks_file = ARTIFACTS_DIR / "hurricane_tracks.csv"
if not tracks_file.exists():
    print("  Extracting hurricane track data from IBTrACS...")
    import xarray as xr
    
    ibtracs_path = DATA_DIR / "Hurricanes" / "IBTracs_since1980"
    if ibtracs_path.exists():
        ds = xr.open_dataset(ibtracs_path, decode_times=False)
        
        tracks = []
        for i in range(len(ds.storm)):
            storm_id_val = ds["sid"].values[i]
            storm_id = storm_id_val.decode('utf-8') if isinstance(storm_id_val, bytes) else str(storm_id_val)
            
            name_val = ds["name"].values[i]
            name = name_val.decode('utf-8') if isinstance(name_val, bytes) else str(name_val)
            
            # Get USA track data
            usa_lat = ds["usa_lat"].values[i, :]
            usa_lon = ds["usa_lon"].values[i, :]
            usa_wind = ds["usa_wind"].values[i, :]
            iso_time = ds["iso_time"].values[i, :]
            
            # Filter valid observations
            valid_mask = ~np.isnan(usa_lat) & ~np.isnan(usa_lon)
            
            if not valid_mask.any():
                continue
            
            # Convert time
            time_vals = []
            for t in iso_time[valid_mask]:
                if isinstance(t, bytes):
                    time_vals.append(t.decode('utf-8'))
                else:
                    time_vals.append(str(t))
            
            storm_track = pd.DataFrame({
                "storm_id": storm_id,
                "name": name,
                "time": pd.to_datetime(time_vals, errors='coerce'),
                "lat": usa_lat[valid_mask],
                "lon": usa_lon[valid_mask],
                "wind_kt": usa_wind[valid_mask]
            })
            
            storm_track = storm_track.dropna(subset=["time", "lat", "lon"])
            if len(storm_track) > 0:
                tracks.append(storm_track)
        
        ds.close()
        
        if tracks:
            all_tracks = pd.concat(tracks, ignore_index=True)
            all_tracks.to_csv(tracks_file, index=False)
            print(f"  Saved: {tracks_file}")
        else:
            print("  Warning: No track data extracted")
            all_tracks = pd.DataFrame()
    else:
        print(f"  Error: IBTrACS file not found")
        all_tracks = pd.DataFrame()
else:
    print(f"  Loading existing tracks: {tracks_file}")
    all_tracks = pd.read_csv(tracks_file)
    all_tracks["time"] = pd.to_datetime(all_tracks["time"])

print(f"  Panel rows: {len(panel_clean)}")
print(f"  Unique storms: {panel_clean['storm_id'].nunique()}")
print(f"  Regions covered: {panel_clean['region'].nunique()}")
print(f"  Rel week range: {panel_clean['rel_week'].min()} to {panel_clean['rel_week'].max()}")
print(f"  Utilization data: {panel_clean['op_util_rate'].notna().sum()} / {len(panel_clean)} rows")
if price_columns_panel:
    price_rows = panel_clean[price_columns_panel].notna().any(axis=1).sum()
    print(f"  Price data: {price_rows} / {len(panel_clean)} rows across {len(price_columns_panel)} products")
else:
    print("  Price data: 0 / {} rows (no price columns merged)".format(len(panel_clean)))
if len(all_tracks) > 0:
    print(f"  Track data: {len(all_tracks)} observations, {all_tracks['storm_id'].nunique()} storms")

# ============================================================================
# Step 2: Sanity visualizations
# ============================================================================
if False:
    print("\n2. Sanity visualizations...")
    
    # 2.1 Average utilization path (region-level overlays)
    util_data = panel_clean[panel_clean["op_util_rate"].notna()].copy()
    if len(util_data) > 0:
        util_avg_region = (util_data.groupby(["region", "rel_week"])["op_util_rate"]
                                   .mean()
                                   .reset_index())
        util_avg = util_avg_region.groupby("rel_week")["op_util_rate"].agg(["mean", "std", "count"])
        util_avg["se"] = util_avg["std"] / np.sqrt(util_avg["count"].clip(lower=1))
        
        fig, ax = plt.subplots(figsize=(10, 6))
        for _, region_series in util_avg_region.groupby("region"):
            ax.plot(region_series["rel_week"], region_series["op_util_rate"],
                    color="lightgray", linewidth=1, alpha=0.6)
        
        ax.plot(util_avg.index, util_avg["mean"], "o-", linewidth=2, markersize=6,
                color="darkblue", label="Gulf average")
        ax.fill_between(util_avg.index,
                        util_avg["mean"] - util_avg["se"],
                        util_avg["mean"] + util_avg["se"],
                        alpha=0.25, color="steelblue", label="±1 SE")
        ax.axvline(0, color="red", linestyle="--", linewidth=2, label="Landfall")
        ax.set_xlabel("Weeks Relative to Landfall (0 = event week)", fontsize=12)
        ax.set_ylabel("Utilization (%)", fontsize=12)
        region_paths = util_data[["storm_id", "region"]].drop_duplicates().shape[0]
        ax.set_title(
            "Average Refinery Utilization Around Hurricane Events\n"
            f"{util_data['storm_id'].nunique()} storms, {region_paths} region-paths",
            fontsize=14
        )
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / "fig_utilization_vs_relweek.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / 'fig_utilization_vs_relweek.png'}")
    
    # 2.2 Average gross input path
    input_data = panel_clean[panel_clean["gross_input"].notna()].copy()
    if len(input_data) > 0:
        # Compute baseline (mean of weeks -8 to -3)
        baseline_weeks = input_data[input_data["rel_week"].between(-8, -3)]
        baseline = baseline_weeks.groupby(["storm_id", "region"])["gross_input"].mean()
        
        # Merge baseline back
        input_merged = input_data.merge(baseline.reset_index(), on=["storm_id", "region"], how="left", suffixes=("", "_baseline"))
        input_merged["pct_deviation"] = ((input_merged["gross_input"] - input_merged["gross_input_baseline"]) / input_merged["gross_input_baseline"]) * 100
        
        input_avg_region = (input_merged.groupby(["region", "rel_week"])["pct_deviation"]
                                       .mean()
                                       .reset_index())
        input_avg = input_avg_region.groupby("rel_week")["pct_deviation"].agg(["mean", "std", "count"])
        input_avg["se"] = input_avg["std"] / np.sqrt(input_avg["count"].clip(lower=1))
        
        fig, ax = plt.subplots(figsize=(10, 6))
        for _, region_series in input_avg_region.groupby("region"):
            ax.plot(region_series["rel_week"], region_series["pct_deviation"],
                    color="darkseagreen", linewidth=1, alpha=0.5)
        
        ax.plot(input_avg.index, input_avg["mean"], "o-", linewidth=2, markersize=6, color="darkgreen", label="Gulf average")
        ax.fill_between(input_avg.index,
                        input_avg["mean"] - input_avg["se"],
                        input_avg["mean"] + input_avg["se"],
                        alpha=0.25, color="green", label="±1 SE")
        ax.axvline(0, color="red", linestyle="--", linewidth=2, label="Landfall")
        ax.axhline(0, color="black", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_xlabel("Weeks Relative to Landfall (0 = event week)", fontsize=12)
        ax.set_ylabel("% Deviation from Baseline", fontsize=12)
        ax.set_title(f"Average Gross Input Around Hurricane Events\n(% deviation from pre-event baseline, N = {input_data['storm_id'].nunique()} events)", fontsize=14)
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / "fig_gross_input_vs_relweek.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / 'fig_gross_input_vs_relweek.png'}")
    
    # 2.3 Price response
    # Only include price columns that exist in the data
    price_cols = [col for col in ["price_rbob", "price_ulsd", "price_wti"] if col in panel.columns]
    price_labels = {"price_rbob": "RBOB", "price_ulsd": "ULSD", "price_wti": "WTI"}
    price_data_dict = {}
    
    for col in price_cols:
        if col in panel_clean.columns:
            price_data = panel_clean[panel_clean[col].notna()].copy()
            if len(price_data) > 0:
                # Get baseline price at rel_week = -1
                baseline_prices = price_data[price_data["rel_week"] == -1].groupby("storm_id")[col].first()
                price_merged = price_data.merge(baseline_prices.reset_index(), on="storm_id", how="left", suffixes=("", "_baseline"))
                price_merged["delta_price"] = price_merged[col] - price_merged[col + "_baseline"]
                price_data_dict[col] = price_merged
    
    if len(price_data_dict) > 0:
        fig, ax = plt.subplots(figsize=(10, 6))
        for col, df in price_data_dict.items():
            price_avg = df.groupby("rel_week")["delta_price"].mean()
            label = price_labels.get(col, col)
            ax.plot(price_avg.index, price_avg.values, "o-", linewidth=2, markersize=6, label=label)
        
        ax.axvline(0, color="red", linestyle="--", linewidth=2, label="Landfall")
        ax.axhline(0, color="black", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_xlabel("Weeks Relative to Landfall (0 = event week)", fontsize=12)
        ax.set_ylabel("Price Change ($/gal, indexed to -1 week = 0)", fontsize=12)
        ax.set_title("Average Price Response Around Hurricane Events", fontsize=14)
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / "fig_price_paths_vs_event.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / 'fig_price_paths_vs_event.png'}")

# ============================================================================
# Step 3: Conditional splits
# ============================================================================
if False:
    print("\n3. Conditional analysis...")
    
    # 3.1 By intensity
    if "max_wind_kt" in panel_clean.columns:
        # Create intensity bins
        panel_clean["intensity_bin"] = pd.cut(
            panel_clean["max_wind_kt"],
            bins=[0, 34, 50, 64, 96, 200],
            labels=["<34 kt", "34-49 kt", "50-63 kt", "64-95 kt", "≥96 kt"]
        )
        
        util_intensity = panel_clean[panel_clean["op_util_rate"].notna()].copy()
        if len(util_intensity) > 0:
            fig, ax = plt.subplots(figsize=(12, 7))
            palette = sns.color_palette("viridis", len(util_intensity["intensity_bin"].cat.categories))
            
            for color, intensity in zip(palette, util_intensity["intensity_bin"].cat.categories):
                intensity_data = util_intensity[util_intensity["intensity_bin"] == intensity]
                if len(intensity_data) > 0:
                    region_series = (intensity_data.groupby(["region", "rel_week"])["op_util_rate"]
                                                   .mean()
                                                   .reset_index())
                    for _, series in region_series.groupby("region"):
                        ax.plot(series["rel_week"], series["op_util_rate"],
                                color=color, linewidth=1, alpha=0.3)
                    intensity_avg = region_series.groupby("rel_week")["op_util_rate"].mean()
                    ax.plot(intensity_avg.index, intensity_avg.values, "o-", linewidth=2,
                            markersize=5, color=color, label=f"{intensity} (N={intensity_data['storm_id'].nunique()} storms)")
            
            ax.axvline(0, color="red", linestyle="--", linewidth=2, label="Landfall")
            ax.set_xlabel("Weeks Relative to Landfall (0 = event week)", fontsize=12)
            ax.set_ylabel("Utilization (%)", fontsize=12)
            ax.set_title("Average Utilization by Storm Intensity", fontsize=14)
            ax.legend(fontsize=9, loc="best")
            ax.grid(alpha=0.3)
            plt.tight_layout()
            plt.savefig(REPORTS_DIR / "fig_utilization_by_intensity.png", dpi=150, bbox_inches="tight")
            plt.close()
            print(f"  Saved: {REPORTS_DIR / 'fig_utilization_by_intensity.png'}")

# ============================================================================
# Step 4: Quantify short-term impacts
# ============================================================================
print("\n4. Quantifying short-term impacts...")

event_impacts = []
region_groups = panel_clean[panel_clean["region"].notna()].groupby(["storm_id", "region"])
for (storm_id, region), storm_data in region_groups:
    storm_data = storm_data.sort_values("rel_week")
    util_data_storm = storm_data[storm_data["op_util_rate"].notna()]
    
    if len(util_data_storm) == 0:
        continue
    
    # Baseline (mean -8 to -3)
    baseline_data = util_data_storm[util_data_storm["rel_week"].between(-8, -3)]
    baseline = baseline_data["op_util_rate"].mean() if len(baseline_data) > 0 else np.nan
    
    # Minimum (-2 to +2)
    min_window = util_data_storm[util_data_storm["rel_week"].between(-2, 2)]
    min_util = min_window["op_util_rate"].min() if len(min_window) > 0 else np.nan
    
    # Recovery (+4 week)
    recovery_data = util_data_storm[util_data_storm["rel_week"] == 4]
    recovery = recovery_data["op_util_rate"].iloc[0] if len(recovery_data) > 0 else np.nan
    
    drop_pp = min_util - baseline if pd.notna(baseline) and pd.notna(min_util) else np.nan
    recovery_pp = recovery - min_util if pd.notna(recovery) and pd.notna(min_util) else np.nan
    
    max_wind = storm_data["max_wind_kt"].iloc[0] if "max_wind_kt" in storm_data.columns else np.nan
    
    event_impacts.append({
        "storm_id": storm_id,
        "region": region,
        "baseline_util": baseline,
        "min_util": min_util,
        "recovery_util": recovery,
        "drop_pp": drop_pp,
        "recovery_pp": recovery_pp,
        "max_wind_kt": max_wind
    })

event_impacts_df = pd.DataFrame(event_impacts)

# Save event impacts summary
if len(event_impacts_df) > 0:
    event_impacts_df.to_csv(ARTIFACTS_DIR / "event_impacts_summary.csv", index=False)
    print(f"  Saved: {ARTIFACTS_DIR / 'event_impacts_summary.csv'}")

# Scatter plot: intensity vs utilization drop
if len(event_impacts_df) > 0:
    valid_impacts = event_impacts_df[event_impacts_df["drop_pp"].notna() & event_impacts_df["max_wind_kt"].notna()]

    if len(valid_impacts) > 0:
        try:
            import statsmodels.api as sm
            
            fig, ax = plt.subplots(figsize=(10, 6))
            region_list = sorted(valid_impacts["region"].dropna().unique())
            colors = sns.color_palette("tab20", len(region_list))
            for color, region in zip(colors, region_list):
                subset = valid_impacts[valid_impacts["region"] == region]
                ax.scatter(subset["max_wind_kt"], subset["drop_pp"],
                           s=90, alpha=0.7, color=color, edgecolors="black",
                           linewidth=0.5, label=region)
            
            # Add regression line (all region-observations)
            X = sm.add_constant(valid_impacts["max_wind_kt"])
            y = valid_impacts["drop_pp"]
            model = sm.OLS(y, X).fit()
            
            x_trend = np.linspace(valid_impacts["max_wind_kt"].min(), valid_impacts["max_wind_kt"].max(), 100)
            y_trend = model.predict(sm.add_constant(x_trend))
            ax.plot(x_trend, y_trend, "r--", linewidth=2, label=f"Trend (R²={model.rsquared:.3f})")
            
            ax.set_xlabel("Max Wind Speed (kt)", fontsize=12)
            ax.set_ylabel("Utilization Drop (pct points)", fontsize=12)
            ax.set_title(f"Storm Intensity vs Utilization Drop\n(N = {len(valid_impacts)} region-events)", fontsize=14)
            ax.legend(fontsize=9, ncol=2)
            ax.grid(alpha=0.3)
            plt.tight_layout()
            plt.savefig(REPORTS_DIR / "fig_intensity_vs_util_drop.png", dpi=150, bbox_inches="tight")
            plt.close()
            print(f"  Saved: {REPORTS_DIR / 'fig_intensity_vs_util_drop.png'}")
            
            print(f"  Correlation: {valid_impacts['max_wind_kt'].corr(valid_impacts['drop_pp']):.3f}")
        except ImportError:
            print("  Warning: statsmodels not available, skipping regression line")

# ============================================================================
# Step 5: Relating refinery impacts to prices
# ============================================================================
if False:
    print("\n5. Relating refinery impacts to prices...")
    
    # For each event, compute mean price change from rel_week 0→+2
    price_changes = []
    for storm_id in panel_clean["storm_id"].unique():
        storm_data = panel_clean[panel_clean["storm_id"] == storm_id].sort_values("rel_week")
        
        if len(storm_data) == 0:
            continue
        
        # Get prices at rel_week 0 and +2
        price_0 = storm_data[storm_data["rel_week"] == 0]
        price_2 = storm_data[storm_data["rel_week"] == 2]
        
        changes = {"storm_id": storm_id}
        
        for col in price_cols:  # Use only columns that exist
            if col in storm_data.columns:
                p0_val = price_0[col].iloc[0] if len(price_0) > 0 and pd.notna(price_0[col].iloc[0]) else np.nan
                p2_val = price_2[col].iloc[0] if len(price_2) > 0 and pd.notna(price_2[col].iloc[0]) else np.nan
                if pd.notna(p0_val) and pd.notna(p2_val):
                    changes[f"delta_{col}"] = p2_val - p0_val
                else:
                    changes[f"delta_{col}"] = np.nan
        
        price_changes.append(changes)
    
    price_changes_df = pd.DataFrame(price_changes)
    
    # Merge with impact summary
    if len(event_impacts_df) > 0 and len(price_changes_df) > 0:
        merged_impacts = event_impacts_df.merge(price_changes_df, on="storm_id", how="inner")
        
        # Plot: drop_pp vs price change
        if "drop_pp" in merged_impacts.columns and "delta_price_rbob" in merged_impacts.columns:
            valid_data = merged_impacts[merged_impacts["drop_pp"].notna() & merged_impacts["delta_price_rbob"].notna()]
            
            if len(valid_data) > 0:
                try:
                    import statsmodels.api as sm
                    
                    fig, ax = plt.subplots(figsize=(10, 6))
                    region_list = sorted(valid_data["region"].dropna().unique())
                    colors = sns.color_palette("tab10", len(region_list))
                    for color, region in zip(colors, region_list):
                        subset = valid_data[valid_data["region"] == region]
                        ax.scatter(subset["drop_pp"], subset["delta_price_rbob"],
                                   s=90, alpha=0.7, color=color, edgecolors="black",
                                   linewidth=0.5, label=region)
                    
                    # Add regression line
                    X = sm.add_constant(valid_data["drop_pp"])
                    y = valid_data["delta_price_rbob"]
                    model = sm.OLS(y, X).fit()
                    
                    x_trend = np.linspace(valid_data["drop_pp"].min(), valid_data["drop_pp"].max(), 100)
                    y_trend = model.predict(sm.add_constant(x_trend))
                    ax.plot(x_trend, y_trend, "r--", linewidth=2, label=f"Trend (R²={model.rsquared:.3f})")
                    
                    ax.set_xlabel("Utilization Drop (pct points, negative = larger outage)", fontsize=12)
                    ax.set_ylabel("RBOB Price Change ($/gal, 0 to +2 weeks)", fontsize=12)
                    ax.set_title(f"Price Response vs Refinery Impact\n(N = {len(valid_data)} region-events)", fontsize=14)
                    ax.legend(fontsize=9, ncol=2)
                    ax.grid(alpha=0.3)
                    plt.tight_layout()
                    plt.savefig(REPORTS_DIR / "fig_price_response_vs_refinery_drop.png", dpi=150, bbox_inches="tight")
                    plt.close()
                    print(f"  Saved: {REPORTS_DIR / 'fig_price_response_vs_refinery_drop.png'}")
                except ImportError:
                    print("  Warning: statsmodels not available, skipping regression line")

print("\n" + "=" * 80)
print("WEATHER ANALYSIS COMPLETE")
print("=" * 80)
