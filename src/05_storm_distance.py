#!/usr/bin/env python3
"""
Spatial analysis of storm distance and refinery impact.
Implements the analysis outlined in 05_storm_distance.md
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
from datetime import datetime
import warnings
import sys
warnings.filterwarnings('ignore')

# Add src to path for utils
sys.path.insert(0, str(Path(__file__).parent))
from utils import load_refinery_locations, get_gulf_regions

# Paths
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REPORTS_DIR = Path(__file__).parent.parent / "reports" / "initial_storm_distance_analysis"
DATA_DIR = Path(__file__).parent.parent / "data"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 80)
print("SPATIAL STORM DISTANCE ANALYSIS")
print("=" * 80)

# ============================================================================
# Helper Functions
# ============================================================================

def haversine(lat1, lon1, lat2, lon2):
    """Calculate distance in km between two lat/lon points using Haversine formula."""
    R = 6371  # Earth radius in km
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat/2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon/2)**2
    c = 2 * np.arcsin(np.sqrt(a))
    return R * c

def classify_region(lat, lon):
    """Classify landfall location into region based on coordinates."""
    if lat >= 28 and lat <= 32 and lon >= -98 and lon <= -94:
        return "TX_COAST"
    elif lat >= 28 and lat <= 32 and lon >= -94 and lon <= -89:
        return "LA_COAST"
    elif lat >= 28 and lat <= 32 and lon >= -89 and lon <= -87:
        return "MS_AL_COAST"
    elif lat >= 24 and lat <= 28 and lon >= -98 and lon <= -80:
        return "FL_COAST"
    else:
        return "OTHER"

# ============================================================================
# Step 1: Load Data
# ============================================================================
print("\n1. Loading data...")

# Load event tape
event_tape = pd.read_csv(ARTIFACTS_DIR / "event_tape.csv")
event_tape["landfall_date"] = pd.to_datetime(event_tape["landfall_date"])
event_tape["landfall_ts"] = pd.to_datetime(event_tape["landfall_ts"])

# Load hurricane tracks to extract landfall coordinates
# Load hurricane tracks if available, otherwise skip track-based analysis
tracks_file = ARTIFACTS_DIR / "hurricane_tracks.csv"
if tracks_file.exists():
    tracks = pd.read_csv(tracks_file)
else:
    print("  Warning: hurricane_tracks.csv not found, skipping track-based analysis")
    tracks = pd.DataFrame()  # Empty dataframe
tracks["time"] = pd.to_datetime(tracks["time"])

# Extract landfall coordinates from tracks
print("  Extracting landfall coordinates from tracks...")
landfall_coords = []
for _, event in event_tape.iterrows():
    storm_tracks = tracks[tracks["storm_id"] == event["storm_id"]].copy()
    if len(storm_tracks) == 0:
        continue
    
    # Normalize timezones
    landfall_ts = pd.to_datetime(event["landfall_ts"])
    if landfall_ts.tz is not None:
        landfall_ts = landfall_ts.tz_localize(None)  # Remove timezone for comparison
    
    # Find closest track point to landfall time
    storm_tracks["time_diff"] = (storm_tracks["time"] - landfall_ts).abs()
    closest_idx = storm_tracks["time_diff"].idxmin()
    closest_point = storm_tracks.loc[closest_idx]
    
    landfall_coords.append({
        "storm_id": event["storm_id"],
        "landfall_lat": closest_point["lat"],
        "landfall_lon": closest_point["lon"]
    })

landfall_df = pd.DataFrame(landfall_coords)
event_tape = event_tape.merge(landfall_df, on="storm_id", how="left")

# Filter to 2000-2025
start_date = pd.Timestamp("2000-01-01")
end_date = pd.Timestamp("2025-12-31")
event_tape_clean = event_tape[
    (event_tape["landfall_date"] >= start_date) & 
    (event_tape["landfall_date"] <= end_date) &
    (event_tape["landfall_lat"].notna())
].copy()

# Load refinery locations - prefer weighted locations if available
refinery_locs, using_weighted = load_refinery_locations(ARTIFACTS_DIR)
if using_weighted:
    print("  Using production-weighted refinery locations...")
else:
    print("  Using region-based refinery locations...")

# Get Gulf Coast regions
gulf_regions = get_gulf_regions(refinery_locs, using_weighted)

print(f"  Events (2000-2025): {len(event_tape_clean)}")
print(f"  Gulf regions: {len(gulf_regions)}")
print(f"  Regions: {gulf_regions['region_code'].unique()}")

# Load event impacts

# Load weekly price panel if available
prices_weekly_path = ARTIFACTS_DIR / 'prices_weekly_wide.parquet'
if prices_weekly_path.exists():
    prices_weekly = pd.read_parquet(prices_weekly_path)
else:
    prices_weekly = None
event_impacts = pd.read_csv(ARTIFACTS_DIR / "event_impacts_summary.csv")

price_changes = None
if (ARTIFACTS_DIR / 'price_changes_by_storm.csv').exists():
    price_changes = pd.read_csv(ARTIFACTS_DIR / 'price_changes_by_storm.csv')

# ============================================================================
# Step 2: Map the Setup
# ============================================================================
print("\n2. Mapping refinery locations and storm landfalls...")

# 2.1 Refinery locations map
fig, ax = plt.subplots(figsize=(14, 10))

# Plot ALL refinery regions for context
print(f"  Plotting {len(refinery_locs)} refinery regions...")
colors_list = plt.cm.Set3(np.linspace(0, 1, len(refinery_locs)))

for idx, (_, region) in enumerate(refinery_locs.iterrows()):
    # Highlight Gulf Coast regions
    is_gulf = "Gulf" in region["facility_name"]
    edge_width = 2.5 if is_gulf else 1.0
    edge_color = 'red' if is_gulf else 'black'
    size = 600 if is_gulf else 400
    
    # Get color as RGBA array and convert to tuple
    color_rgba = colors_list[idx]
    color_tuple = tuple(color_rgba[:3])  # RGB only, no alpha
    
    ax.scatter(region["lon_center"], region["lat_center"], 
              s=size, color=color_tuple, alpha=0.7, 
              label=region["facility_name"], edgecolors=edge_color, linewidth=edge_width)
    ax.text(region["lon_center"] + 0.5, region["lat_center"], 
           region["facility_name"], fontsize=9, fontweight='bold' if is_gulf else 'normal')
    print(f"    Plotted: {region['facility_name']} at ({region['lon_center']:.2f}, {region['lat_center']:.2f})")

ax.set_xlabel("Longitude", fontsize=12)
ax.set_ylabel("Latitude", fontsize=12)
ax.set_title("Approximate Refinery Locations (U.S. Regions)\nRed borders = Gulf Coast (hurricane-affected)", fontsize=14, fontweight='bold')
ax.legend(loc='best', fontsize=8, ncol=2)
ax.grid(alpha=0.3)
# Set appropriate bounds for all US regions
ax.set_xlim(-125, -70)
ax.set_ylim(24, 48)

plt.tight_layout()
plt.savefig(REPORTS_DIR / "fig_refinery_map.png", dpi=150, bbox_inches="tight")
plt.close()
print(f"  Saved: {REPORTS_DIR / 'fig_refinery_map.png'}")

# 2.2 Overlay hurricane landfalls
fig, ax = plt.subplots(figsize=(14, 10))

# Plot ALL refinery regions
print(f"  Plotting {len(refinery_locs)} refinery regions with landfalls...")
colors_list = plt.cm.Set3(np.linspace(0, 1, len(refinery_locs)))

for idx, (_, region) in enumerate(refinery_locs.iterrows()):
    # Highlight Gulf Coast regions
    is_gulf = "Gulf" in region["facility_name"]
    edge_width = 2.5 if is_gulf else 1.0
    edge_color = 'red' if is_gulf else 'black'
    size = 600 if is_gulf else 400
    
    # Get color as RGBA array and convert to tuple
    color_rgba = colors_list[idx]
    color_tuple = tuple(color_rgba[:3])  # RGB only, no alpha
    
    ax.scatter(region["lon_center"], region["lat_center"], 
              s=size, color=color_tuple, alpha=0.7, 
              label=region["facility_name"], edgecolors=edge_color, linewidth=edge_width)

# Plot landfall points
landfall_points = event_tape_clean[event_tape_clean["landfall_lat"].notna()].copy()
ax.scatter(landfall_points["landfall_lon"], landfall_points["landfall_lat"], 
          c='red', marker='x', s=100, linewidth=2, label="Hurricane Landfalls", alpha=0.6)

# Label top 5 strongest storms
top5 = landfall_points.nlargest(5, "max_wind_kt")
for _, row in top5.iterrows():
    ax.text(row["landfall_lon"] + 0.2, row["landfall_lat"], 
           f"{row['name']} ({row['max_wind_kt']:.0f}kt)", 
           fontsize=8, fontweight='bold', color='darkred')

ax.set_xlabel("Longitude", fontsize=12)
ax.set_ylabel("Latitude", fontsize=12)
ax.set_title("Refinery Locations and Hurricane Landfalls (2000-2025)\nRed borders = Gulf Coast regions", fontsize=14, fontweight='bold')
ax.legend(loc='best', fontsize=8, ncol=2)
ax.grid(alpha=0.3)
# Show all US regions (same bounds as first map)
ax.set_xlim(-125, -70)
ax.set_ylim(24, 48)

plt.tight_layout()
plt.savefig(REPORTS_DIR / "fig_refinery_map_with_storms.png", dpi=150, bbox_inches="tight")
plt.close()
print(f"  Saved: {REPORTS_DIR / 'fig_refinery_map_with_storms.png'}")

# ============================================================================
# Step 3: Distance to Landfall vs. Impact
# ============================================================================
print("\n3. Computing distances and impact relationships...")

# Create refinery-event pairs
# IMPORTANT: We ONLY use Refinery_Region level locations (the 14 regions with production-weighted locations)
# We do NOT use individual refineries because we have no utilization data for individual refineries.
# Utilization data is only available at Refinery_Region level.
ref_event_pairs = []

# Check if we have Refinery_Region level locations
use_refinery_regions = (using_weighted and 
                       "region_type" in refinery_locs.columns and 
                       refinery_locs["region_type"].iloc[0] == "refinery_region")

if use_refinery_regions:
    print("  Using Refinery_Region level locations (matches utilization data granularity)...")
    print(f"  Using {len(gulf_regions)} Gulf Coast Refinery_Regions with production-weighted locations")
    # Use gulf_regions which already contains only Gulf Coast Refinery_Regions
    for _, event in event_tape_clean.iterrows():
        if pd.isna(event["landfall_lat"]) or pd.isna(event["landfall_lon"]):
            continue
        
        for _, region in gulf_regions.iterrows():
            dist_km = haversine(
                region["lat_center"], region["lon_center"],
                event["landfall_lat"], event["landfall_lon"]
            )
            
            ref_event_pairs.append({
                "storm_id": event["storm_id"],
                "name": event["name"],
                "region": region["facility_name"],
                "region_code": region["region_code"],
                "ref_lat": region["lat_center"],
                "ref_lon": region["lon_center"],
                "landfall_lat": event["landfall_lat"],
                "landfall_lon": event["landfall_lon"],
                "distance_km": dist_km,
                "max_wind_kt": event["max_wind_kt"],
                "landfall_date": event["landfall_date"]
            })
    print(f"  Created {len(ref_event_pairs)} refinery-region-event pairs")
else:
    # Fallback: Use PADD centers if Refinery_Region locations not available
    print("  Warning: Refinery_Region locations not found, falling back to PADD centers...")
    print("  Note: This is less precise. Please ensure refinery_region_locations_weighted.csv exists.")
    for _, event in event_tape_clean.iterrows():
        if pd.isna(event["landfall_lat"]) or pd.isna(event["landfall_lon"]):
            continue
        
        for _, region in gulf_regions.iterrows():
            dist_km = haversine(
                region["lat_center"], region["lon_center"],
                event["landfall_lat"], event["landfall_lon"]
            )
            
            ref_event_pairs.append({
                "storm_id": event["storm_id"],
                "name": event["name"],
                "region": region["facility_name"],
                "region_code": region["region_code"],
                "ref_lat": region["lat_center"],
                "ref_lon": region["lon_center"],
                "landfall_lat": event["landfall_lat"],
                "landfall_lon": event["landfall_lon"],
                "distance_km": dist_km,
                "max_wind_kt": event["max_wind_kt"],
                "landfall_date": event["landfall_date"]
            })

ref_event_df = pd.DataFrame(ref_event_pairs)

# Merge with event impacts
ref_event_df = ref_event_df.merge(
    event_impacts[["storm_id", "region", "drop_pp", "recovery_pp"]],
    left_on=["storm_id", "region"],
    right_on=["storm_id", "region"],
    how="left"
)

print(f"  Refinery-event pairs: {len(ref_event_df)}")
print(f"  Pairs with impact data: {ref_event_df['drop_pp'].notna().sum()}")

# Attach price changes if available
if price_changes is not None:
    ref_event_df = ref_event_df.merge(
        price_changes,
        on='storm_id',
        how='left'
    )
    price_cols_available = [c for c in price_changes.columns if c.startswith('delta_')]
    print(f"  Price change columns merged: {price_cols_available}")
else:
    price_cols_available = []

# 3.2 Scatter plot with bins
if ref_event_df["drop_pp"].notna().any():
    fig, ax = plt.subplots(figsize=(12, 7))
    
    # Scatter plot
    valid_data = ref_event_df[ref_event_df["drop_pp"].notna()].copy()
    scatter = ax.scatter(valid_data["distance_km"], valid_data["drop_pp"], 
                        c=valid_data["max_wind_kt"], cmap='viridis', 
                        s=100, alpha=0.6, edgecolors='black', linewidth=0.5)
    
    # Overlay average by 50 km bins
    valid_data["distance_bin"] = (valid_data["distance_km"] // 50) * 50
    bin_means = valid_data.groupby("distance_bin")["drop_pp"].mean()
    bin_counts = valid_data.groupby("distance_bin")["drop_pp"].count()
    
    # Only plot bins with at least 3 observations
    bin_means_filtered = bin_means[bin_counts >= 3]
    ax.plot(bin_means_filtered.index, bin_means_filtered.values, 
           'ro-', linewidth=3, markersize=10, label="Mean (50km bins, N≥3)")
    
    ax.set_xlabel("Distance to Landfall (km)", fontsize=12)
    ax.set_ylabel("Utilization Drop (percentage points)", fontsize=12)
    ax.set_title("Refinery Impact vs. Distance to Hurricane Landfall", fontsize=14, fontweight='bold')
    ax.legend(fontsize=10)
    ax.grid(alpha=0.3)
    
    # Add colorbar
    cbar = plt.colorbar(scatter, ax=ax)
    cbar.set_label("Max Wind Speed (kt)", fontsize=10)
    
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "fig_drop_vs_distance.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {REPORTS_DIR / 'fig_drop_vs_distance.png'}")

# ============================================================================
# Step 4: Geographic Patterns
# ============================================================================
print("\n4. Analyzing geographic patterns...")

# 4.1 Spatial gradient map
if ref_event_df["drop_pp"].notna().any():
    region_avg_drops = ref_event_df.groupby("region_code")["drop_pp"].mean().reset_index()
    region_avg_drops = region_avg_drops.rename(columns={"drop_pp": "avg_drop_pp"})
    
    # Merge back to get coordinates
    region_avg_drops = region_avg_drops.merge(
        gulf_regions[["region_code", "lat_center", "lon_center", "facility_name"]],
        on="region_code", how="left"
    )
    
    fig, ax = plt.subplots(figsize=(12, 8))
    
    # Plot background map area
    ax.set_xlim(-100, -80)
    ax.set_ylim(24, 32)
    
    # Plot regions with color-coded drops
    for _, row in region_avg_drops.iterrows():
        if pd.notna(row["avg_drop_pp"]):
            # Color by drop magnitude (more negative = darker red)
            color_intensity = min(abs(row["avg_drop_pp"]) / 10, 1.0)
            color = plt.cm.Reds(color_intensity)
            
            ax.scatter(row["lon_center"], row["lat_center"], 
                      s=2000, c=[color], alpha=0.7, 
                      edgecolors='black', linewidth=2)
            ax.text(row["lon_center"], row["lat_center"], 
                   f"{row['avg_drop_pp']:.1f}pp", 
                   ha='center', va='center', fontsize=11, fontweight='bold')
            ax.text(row["lon_center"], row["lat_center"] - 0.5, 
                   row["facility_name"], ha='center', fontsize=9)
    
    # Add landfall points for reference
    ax.scatter(landfall_points["landfall_lon"], landfall_points["landfall_lat"], 
              c='gray', marker='x', s=50, alpha=0.3)
    
    ax.set_xlabel("Longitude", fontsize=12)
    ax.set_ylabel("Latitude", fontsize=12)
    ax.set_title("Average Utilization Drop by Region (Color-Coded)", fontsize=14, fontweight='bold')
    ax.grid(alpha=0.3)
    
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "fig_geo_util_drop_map.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {REPORTS_DIR / 'fig_geo_util_drop_map.png'}")

# 4.2 Storm counts by region
event_tape_clean["region"] = event_tape_clean.apply(
    lambda r: classify_region(r["landfall_lat"], r["landfall_lon"]), axis=1
)
storm_counts = event_tape_clean["region"].value_counts()

fig, ax = plt.subplots(figsize=(10, 6))
storm_counts.plot(kind='bar', ax=ax, color='steelblue', alpha=0.7, edgecolor='black')
ax.set_xlabel("Region", fontsize=12)
ax.set_ylabel("Number of Storm Landfalls", fontsize=12)
ax.set_title("Hurricane Landfalls by Region (2000-2025)", fontsize=14, fontweight='bold')
ax.tick_params(axis='x', rotation=45)
ax.grid(alpha=0.3, axis='y')

# Add value labels
for i, v in enumerate(storm_counts.values):
    ax.text(i, v + 0.5, str(int(v)), ha='center', va='bottom', fontweight='bold')

plt.tight_layout()
plt.savefig(REPORTS_DIR / "fig_storm_counts_by_region.png", dpi=150, bbox_inches="tight")
plt.close()
print(f"  Saved: {REPORTS_DIR / 'fig_storm_counts_by_region.png'}")

# ============================================================================
# Step 5: Temporal Patterns
# ============================================================================
print("\n5. Analyzing temporal patterns...")

event_tape_clean["year"] = event_tape_clean["landfall_date"].dt.year
event_tape_clean["decade"] = (event_tape_clean["year"] // 10) * 10

decade_region_counts = event_tape_clean.groupby(["decade", "region"]).size().reset_index(name="count")
decade_region_counts = decade_region_counts.pivot(index="decade", columns="region", values="count").fillna(0)

fig, ax = plt.subplots(figsize=(12, 7))
decade_region_counts.plot(kind='bar', ax=ax, width=0.8, alpha=0.8)
ax.set_xlabel("Decade", fontsize=12)
ax.set_ylabel("Number of Storms", fontsize=12)
ax.set_title("Hurricane Landfalls by Decade and Region", fontsize=14, fontweight='bold')
ax.legend(title="Region", fontsize=9, title_fontsize=10)
ax.tick_params(axis='x', rotation=0)
ax.grid(alpha=0.3, axis='y')

plt.tight_layout()
plt.savefig(REPORTS_DIR / "fig_storm_frequency_by_decade.png", dpi=150, bbox_inches="tight")
plt.close()
print(f"  Saved: {REPORTS_DIR / 'fig_storm_frequency_by_decade.png'}")

# ============================================================================
# Step 6: Price responses by product and region
# ============================================================================
if price_changes is not None and price_cols_available:
    print("\n6. Price responses by product and region...")
    for price_col in price_cols_available:
        price_label = price_col.replace("delta_", "")
        fig, ax = plt.subplots(figsize=(12, 7))
        valid_price = ref_event_df[ref_event_df[price_col].notna() & ref_event_df["drop_pp"].notna()].copy()
        if len(valid_price) == 0:
            plt.close(fig)
            continue
        
        for region in sorted(valid_price["region"].dropna().unique()):
            subset = valid_price[valid_price["region"] == region]
            ax.scatter(subset["drop_pp"], subset[price_col], s=70, alpha=0.5, label=region)
        
        ax.axvline(0, color="black", linestyle="--", linewidth=1)
        ax.axhline(0, color="gray", linestyle=":", linewidth=1)
        ax.set_xlabel("Utilization Drop (pp)", fontsize=12)
        ax.set_ylabel(price_label, fontsize=12)
        ax.set_title(f"Price Response vs Utilization Drop ({price_label})", fontsize=14)
        ax.legend(fontsize=8, ncol=2)
        ax.grid(alpha=0.3)
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / f"fig_price_response_{price_label}.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / f'fig_price_response_{price_label}.png'}")

# ============================================================================
# Step 6: Wind vs. Distance Heatmap
# ============================================================================
print("\n6. Creating wind vs. distance heatmap...")

if ref_event_df["drop_pp"].notna().any():
    valid_data = ref_event_df[ref_event_df["drop_pp"].notna()].copy()
    
    # Create bins
    distance_bins = np.arange(0, 600, 50)
    wind_bins = np.arange(0, 160, 20)
    
    valid_data["distance_bin"] = pd.cut(valid_data["distance_km"], bins=distance_bins, labels=distance_bins[:-1])
    valid_data["wind_bin"] = pd.cut(valid_data["max_wind_kt"], bins=wind_bins, labels=wind_bins[:-1])
    
    heatmap_data = valid_data.groupby(["distance_bin", "wind_bin"])["drop_pp"].mean().reset_index()
    heatmap_pivot = heatmap_data.pivot(index="wind_bin", columns="distance_bin", values="drop_pp")
    
    fig, ax = plt.subplots(figsize=(12, 8))
    sns.heatmap(heatmap_pivot, annot=True, fmt='.1f', cmap='RdBu_r', center=0, 
                ax=ax, cbar_kws={'label': 'Mean Utilization Drop (pp)'})
    ax.set_xlabel("Distance to Landfall (km)", fontsize=12)
    ax.set_ylabel("Max Wind Speed (kt)", fontsize=12)
    ax.set_title("Impact Heatmap: Wind Speed vs. Distance to Landfall", fontsize=14, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / "fig_heatmap_distance_wind_vs_drop.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {REPORTS_DIR / 'fig_heatmap_distance_wind_vs_drop.png'}")

# ============================================================================
# Step 7: Combined Effect Plots
# ============================================================================
print("\n7. Combined effect analysis...")

# 7.1 Regression
if ref_event_df["drop_pp"].notna().any():
    try:
        import statsmodels.api as sm
        use_statsmodels = True
    except ImportError:
        use_statsmodels = False
    
    reg_data = ref_event_df[ref_event_df["drop_pp"].notna()].copy()
    
    # Create region dummies
    region_dummies = pd.get_dummies(reg_data["region_code"], prefix="region")
    reg_data = pd.concat([reg_data, region_dummies], axis=1)
    
    # Prepare features
    feature_cols = ["max_wind_kt", "distance_km"] + list(region_dummies.columns)
    X = reg_data[feature_cols].fillna(0).astype(float)
    y = reg_data["drop_pp"].astype(float)
    
    # Fit model
    if use_statsmodels:
        X_with_const = sm.add_constant(X.values)
        model = sm.OLS(y.values, X_with_const).fit()
        r_squared = model.rsquared
        coefs = model.params[1:]  # Skip constant (already array)
        coefs_full = model.params
        print(f"  Regression R²: {r_squared:.3f}")
        print(f"  Coefficients:")
        for i, col in enumerate(feature_cols):
            print(f"    {col}: {coefs[i]:.4f}")
    else:
        # Simple numpy OLS
        X_arr = np.column_stack([np.ones(len(X)), X.values])
        coefs_full = np.linalg.lstsq(X_arr, y.values, rcond=None)[0]
        y_pred = X_arr @ coefs_full
        r_squared = 1 - np.sum((y.values - y_pred)**2) / np.sum((y.values - y.mean())**2)
        coefs = coefs_full[1:]  # Skip constant
        print(f"  Regression R²: {r_squared:.3f}")
        print(f"  Coefficients:")
        for i, col in enumerate(feature_cols):
            print(f"    {col}: {coefs[i]:.4f}")
    
    # 7.2 Interaction plot
    reg_data["distance_band"] = pd.cut(reg_data["distance_km"], bins=[0, 150, 300, 1000], 
                                       labels=["<150 km", "150-300 km", ">300 km"])
    
    # Predict by wind at different distances
    wind_range = np.arange(30, 150, 10)
    predictions = {}
    
    # Use average region dummies for prediction
    avg_region_dummies = reg_data[region_dummies.columns].mean()
    
    for band in ["<150 km", "150-300 km"]:
        band_data = reg_data[reg_data["distance_band"] == band]
        if len(band_data) == 0:
            continue
        
        # Use average distance for band
        avg_dist = band_data["distance_km"].mean()
        preds = []
        
        for wind in wind_range:
            # Create feature vector
            X_pred = np.zeros(len(feature_cols))
            X_pred[0] = wind  # max_wind_kt
            X_pred[1] = avg_dist  # distance_km
            for i, col in enumerate(region_dummies.columns, start=2):
                X_pred[i] = avg_region_dummies[col]
            
            # Predict
            if use_statsmodels:
                X_pred_const = np.concatenate([[1], X_pred])
                pred = model.predict(X_pred_const)[0]
            else:
                X_pred_full = np.concatenate([[1], X_pred])
                pred = X_pred_full @ coefs_full
            
            preds.append(pred)
        
        predictions[band] = preds
    
    if len(predictions) > 0:
        fig, ax = plt.subplots(figsize=(10, 6))
        for band, preds in predictions.items():
            ax.plot(wind_range, preds, 'o-', linewidth=2, markersize=8, label=band)
        
        ax.set_xlabel("Max Wind Speed (kt)", fontsize=12)
        ax.set_ylabel("Predicted Utilization Drop (pp)", fontsize=12)
        ax.set_title("Impact by Wind Speed: Proximity Amplifies Intensity Effect", fontsize=14, fontweight='bold')
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        ax.axhline(0, color='black', linestyle='--', linewidth=1, alpha=0.5)
        
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / "fig_drop_vs_wind_by_distance.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / 'fig_drop_vs_wind_by_distance.png'}")

# ============================================================================
# Step 8: Spatial Case Studies
# ============================================================================
print("\n8. Creating spatial case studies...")

case_storms = {
    "Harvey": "HARVEY",
    "Ida": "IDA",
    "Katrina": "KATRINA"
}

for case_name, name_pattern in case_storms.items():
    storm_match = event_tape_clean[
        event_tape_clean["name"].str.contains(name_pattern, case=False, na=False)
    ]
    
    if len(storm_match) == 0:
        print(f"  {case_name} not found, skipping...")
        continue
    
    # Get most intense
    storm_match = storm_match.sort_values("max_wind_kt", ascending=False)
    storm = storm_match.iloc[0]
    
    # Get storm track
    storm_tracks = tracks[tracks["storm_id"] == storm["storm_id"]].copy()
    
    if len(storm_tracks) == 0:
        print(f"  No track data for {case_name}, skipping...")
        continue
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(16, 7))
    
    # Map plot
    # Plot storm track
    storm_tracks_gulf = storm_tracks[
        (storm_tracks["lat"] >= 24) & (storm_tracks["lat"] <= 32) &
        (storm_tracks["lon"] >= -100) & (storm_tracks["lon"] <= -80)
    ]
    ax1.plot(storm_tracks_gulf["lon"], storm_tracks_gulf["lat"], 
            'b-', linewidth=2, alpha=0.6, label="Storm Track")
    
    # Plot landfall
    ax1.scatter(storm["landfall_lon"], storm["landfall_lat"], 
               c='red', marker='x', s=200, linewidth=3, label="Landfall")
    
    # Plot wind circle (64 kt radius ~ 120 km)
    circle = plt.Circle((storm["landfall_lon"], storm["landfall_lat"]), 
                       120/111, color='red', fill=False, linewidth=2, linestyle='--')
    ax1.add_patch(circle)
    
    # Plot refineries
    for _, region in gulf_regions.iterrows():
        dist = haversine(region["lat_center"], region["lon_center"],
                        storm["landfall_lat"], storm["landfall_lon"])
        if dist <= 200:  # Within 200 km
            color = 'orange' if dist <= 120 else 'yellow'
            ax1.scatter(region["lon_center"], region["lat_center"], 
                       s=500, c=color, alpha=0.7, edgecolors='black', linewidth=2)
            ax1.text(region["lon_center"] + 0.3, region["lat_center"], 
                    region["facility_name"], fontsize=9)
    
    ax1.set_xlabel("Longitude", fontsize=11)
    ax1.set_ylabel("Latitude", fontsize=11)
    ax1.set_title(f"{case_name} ({storm['name']}) - Spatial Impact\nMax Wind: {storm['max_wind_kt']:.0f} kt", 
                  fontsize=13, fontweight='bold')
    ax1.legend(fontsize=9)
    ax1.grid(alpha=0.3)
    ax1.set_xlim(-100, -80)
    ax1.set_ylim(24, 32)
    
    # Time series inset
    if storm["storm_id"] in event_impacts["storm_id"].values:
        impact = event_impacts[event_impacts["storm_id"] == storm["storm_id"]].iloc[0]
        ax2.text(0.5, 0.7, f"Utilization Drop: {impact['drop_pp']:.1f} pp", 
                ha='center', va='center', transform=ax2.transAxes, fontsize=12, fontweight='bold')
        ax2.text(0.5, 0.5, f"Recovery: {impact['recovery_pp']:.1f} pp", 
                ha='center', va='center', transform=ax2.transAxes, fontsize=12)
        ax2.text(0.5, 0.3, f"Baseline: {impact['baseline_util']:.1f}%", 
                ha='center', va='center', transform=ax2.transAxes, fontsize=12)
        ax2.text(0.5, 0.1, f"Min: {impact['min_util']:.1f}%", 
                ha='center', va='center', transform=ax2.transAxes, fontsize=12)
    else:
        ax2.text(0.5, 0.5, "No impact data available", 
                ha='center', va='center', transform=ax2.transAxes, fontsize=12)
    
    ax2.axis('off')
    ax2.set_title(f"{case_name} Impact Summary", fontsize=12, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(REPORTS_DIR / f"fig_case_{case_name}_map.png", dpi=150, bbox_inches="tight")
    plt.close()
    print(f"  Saved: {REPORTS_DIR / f'fig_case_{case_name}_map.png'}")

# ============================================================================
# Step 9: Summary Tables
# ============================================================================
print("\n9. Generating summary tables...")

summary_data = ref_event_df[ref_event_df["drop_pp"].notna()].copy()

summary_text = f"""# Storm Effect Summary

Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## Overall Statistics

| Metric | Mean | Median | 10th pct | 90th pct |
|--------|------|--------|----------|----------|
| Distance to landfall (km) | {summary_data['distance_km'].mean():.1f} | {summary_data['distance_km'].median():.1f} | {summary_data['distance_km'].quantile(0.1):.1f} | {summary_data['distance_km'].quantile(0.9):.1f} |
| Utilization drop (pp) | {summary_data['drop_pp'].mean():.2f} | {summary_data['drop_pp'].median():.2f} | {summary_data['drop_pp'].quantile(0.1):.2f} | {summary_data['drop_pp'].quantile(0.9):.2f} |
| Recovery (pp @+4w) | {summary_data['recovery_pp'].mean():.2f} | {summary_data['recovery_pp'].median():.2f} | {summary_data['recovery_pp'].quantile(0.1):.2f} | {summary_data['recovery_pp'].quantile(0.9):.2f} |

## Regional Statistics

| Region | Avg Util Drop (pp) | Avg Recovery (pp) | # Events |
|--------|-------------------|-------------------|----------|
"""

region_summary = summary_data.groupby("region_code").agg({
    "drop_pp": "mean",
    "recovery_pp": "mean",
    "storm_id": "nunique"
}).reset_index()
region_summary = region_summary.rename(columns={"storm_id": "n_events"})

for _, row in region_summary.iterrows():
    summary_text += f"| {row['region_code']} | {row['drop_pp']:.2f} | {row['recovery_pp']:.2f} | {int(row['n_events'])} |\n"

summary_text += f"""

## Regression Results

R²: {r_squared:.3f}

### Coefficients:
"""

for i, col in enumerate(feature_cols):
    summary_text += f"- **{col}**: {coefs[i]:.4f}\n"

with open(REPORTS_DIR / "storm_effect_summary.md", "w") as f:
    f.write(summary_text)

print(f"  Saved: {REPORTS_DIR / 'storm_effect_summary.md'}")

print("\n" + "=" * 80)
print("SPATIAL DISTANCE ANALYSIS COMPLETE")
print("=" * 80)
