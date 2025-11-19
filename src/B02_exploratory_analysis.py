#!/usr/bin/env python3
"""
Build weekly refinery-region wind features by averaging NOAA grid wind speeds
within multiple radii and merge with utilization metrics.
"""
import math
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns


ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REPORTS_DIR = Path(__file__).parent.parent / "reports" / "avg_wind_analysis"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_PATH = ARTIFACTS_DIR / "refinery_region_wind_weekly.parquet"

WIND_WEEKLY_PATH = ARTIFACTS_DIR / "wind_speed_weekly.parquet"
REGION_LOC_PATH = ARTIFACTS_DIR / "refinery_region_locations_weighted.csv"
REFINERY_WEEKLY_PATH = ARTIFACTS_DIR / "refinery_regions_weekly.parquet"

print("=" * 80)
print("REFINERY REGION WIND FEATURE BUILDER")
print("=" * 80)


def haversine_km(lat1, lon1, lats, lons):
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = np.radians(lats)
    lon2_rad = np.radians(lons)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad
    a = np.sin(dlat / 2) ** 2 + np.cos(lat1_rad) * np.cos(lat2_rad) * np.sin(dlon / 2) ** 2
    c = 2 * np.arcsin(np.sqrt(a))
    return 6371.0 * c


def compute_dynamic_radii(row):
    radii = []
    lat_std = row.get("lat_std")
    lon_std = row.get("lon_std")
    lat_center = row.get("lat_center")

    sigma_candidates = []
    if pd.notna(lat_std) and lat_std > 0:
        sigma_candidates.append(abs(lat_std) * 111.0)
    if pd.notna(lon_std) and lon_std > 0 and pd.notna(lat_center):
        sigma_candidates.append(abs(lon_std) * 111.0 * math.cos(math.radians(lat_center)))

    if sigma_candidates:
        sigma = max(sigma_candidates)
        radii.append(("sigma", sigma))
        radii.append(("2sigma", sigma * 2))

    radii.extend([
        ("150km", 150.0),
        ("300km", 300.0),
        ("500km", 500.0),
    ])

    # Deduplicate while preserving order
    seen = set()
    deduped = []
    for label, radius in radii:
        key = (label, round(radius, 1))
        if key not in seen:
            seen.add(key)
            deduped.append((label, radius))
    return deduped


def load_inputs():
    wind = pd.read_parquet(WIND_WEEKLY_PATH)
    wind["week"] = pd.to_datetime(wind["week"])
    print(f"  Wind weekly rows: {len(wind)} (weeks={wind['week'].nunique()})")

    regions = pd.read_csv(REGION_LOC_PATH)
    regions = regions.rename(columns={
        "Refinery_Region": "region",
        "lat_center": "lat_center",
        "lon_center": "lon_center",
        "lat_std": "lat_std",
        "lon_std": "lon_std"
    })

    refinery = pd.read_parquet(REFINERY_WEEKLY_PATH)
    refinery["date"] = pd.to_datetime(refinery["date"])
    util = (
        refinery[refinery["metric"] == "Op_Util_Rate"]
        [["date", "region", "value"]]
        .rename(columns={"date": "week", "value": "op_util_rate"})
    )
    util["week"] = pd.to_datetime(util["week"])
    return wind, regions, util


def plot_wind_distributions(region_wind):
    """Plot wind speed distributions by region and aggregated."""
    print("\nCreating wind speed distribution plots...")
    
    # Use a representative radius (e.g., 300km or sigma if available)
    radius_options = ["300km", "sigma", "150km"]
    selected_radius = None
    for r in radius_options:
        if r in region_wind["radius_label"].unique():
            selected_radius = r
            break
    
    if selected_radius is None:
        selected_radius = region_wind["radius_label"].unique()[0]
    
    df_plot = region_wind[region_wind["radius_label"] == selected_radius].copy()
    df_plot = df_plot.dropna(subset=["region_avg_wind_speed"])
    
    # Separate individual regions from ALL
    regions_individual = sorted([r for r in df_plot["region"].unique() if r != "ALL"])
    
    # 1. Distribution by region (individual regions)
    if len(regions_individual) > 0:
        ncols = 3
        nrows = (len(regions_individual) + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 4 * nrows))
        axes = np.array(axes).flatten()
        
        for idx, region in enumerate(regions_individual):
            ax = axes[idx]
            subset = df_plot[df_plot["region"] == region]["region_avg_wind_speed"]
            ax.hist(subset, bins=30, alpha=0.7, color="steelblue", edgecolor="black")
            ax.axvline(subset.mean(), color="red", linestyle="--", linewidth=2, label=f"Mean: {subset.mean():.2f}")
            ax.set_title(f"{region}\n(n={len(subset)}, std={subset.std():.2f})", fontsize=10)
            ax.set_xlabel("Wind Speed (m/s)")
            ax.set_ylabel("Frequency")
            ax.legend(fontsize=8)
            ax.grid(alpha=0.3)
        
        # Hide unused subplots
        for idx in range(len(regions_individual), len(axes)):
            axes[idx].axis("off")
        
        fig.suptitle(f"Wind Speed Distribution by Region ({selected_radius})", fontsize=14, y=1.0)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"fig_wind_distribution_by_region_{selected_radius}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  Saved fig_wind_distribution_by_region_{selected_radius}.png")
    
    # 2. Aggregated distribution (ALL regions)
    if "ALL" in df_plot["region"].unique():
        fig, ax = plt.subplots(figsize=(8, 5))
        subset_all = df_plot[df_plot["region"] == "ALL"]["region_avg_wind_speed"]
        ax.hist(subset_all, bins=40, alpha=0.7, color="darkgreen", edgecolor="black")
        ax.axvline(subset_all.mean(), color="red", linestyle="--", linewidth=2, 
                   label=f"Mean: {subset_all.mean():.2f} m/s")
        ax.axvline(subset_all.median(), color="orange", linestyle="--", linewidth=2, 
                   label=f"Median: {subset_all.median():.2f} m/s")
        ax.set_title(f"Wind Speed Distribution - ALL Regions ({selected_radius})\n"
                    f"n={len(subset_all)}, std={subset_all.std():.2f} m/s", fontsize=12)
        ax.set_xlabel("Wind Speed (m/s)")
        ax.set_ylabel("Frequency")
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"fig_wind_distribution_ALL_{selected_radius}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  Saved fig_wind_distribution_ALL_{selected_radius}.png")
    
    # 3. Box plot comparing regions
    if len(regions_individual) > 0:
        fig, ax = plt.subplots(figsize=(12, 6))
        plot_data = df_plot[df_plot["region"].isin(regions_individual)]
        plot_data = plot_data.sort_values("region")
        sns.boxplot(data=plot_data, x="region", y="region_avg_wind_speed", ax=ax)
        ax.set_title(f"Wind Speed Distribution Comparison by Region ({selected_radius})", fontsize=12)
        ax.set_xlabel("Region")
        ax.set_ylabel("Wind Speed (m/s)")
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
        ax.grid(alpha=0.3, axis="y")
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"fig_wind_boxplot_by_region_{selected_radius}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  Saved fig_wind_boxplot_by_region_{selected_radius}.png")


def plot_wind_timeseries(region_wind):
    """Plot time series of wind speed by region."""
    print("\nCreating wind speed time series plots...")
    
    # Use a representative radius
    radius_options = ["300km", "sigma", "150km"]
    selected_radius = None
    for r in radius_options:
        if r in region_wind["radius_label"].unique():
            selected_radius = r
            break
    
    if selected_radius is None:
        selected_radius = region_wind["radius_label"].unique()[0]
    
    df_plot = region_wind[region_wind["radius_label"] == selected_radius].copy()
    df_plot = df_plot.dropna(subset=["region_avg_wind_speed"])
    df_plot = df_plot.sort_values("week")
    
    # Time series for ALL regions
    if "ALL" in df_plot["region"].unique():
        fig, ax = plt.subplots(figsize=(12, 5))
        subset_all = df_plot[df_plot["region"] == "ALL"]
        ax.plot(subset_all["week"], subset_all["region_avg_wind_speed"], 
               linewidth=1.5, color="darkgreen", alpha=0.7)
        ax.fill_between(subset_all["week"], subset_all["region_avg_wind_speed"], 
                       alpha=0.3, color="darkgreen")
        ax.set_title(f"Wind Speed Time Series - ALL Regions ({selected_radius})", fontsize=12)
        ax.set_xlabel("Date")
        ax.set_ylabel("Wind Speed (m/s)")
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"fig_wind_timeseries_ALL_{selected_radius}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  Saved fig_wind_timeseries_ALL_{selected_radius}.png")
    
    # Time series for individual regions (small multiples)
    regions_individual = sorted([r for r in df_plot["region"].unique() if r != "ALL"])
    if len(regions_individual) > 0:
        ncols = 3
        nrows = (len(regions_individual) + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 3 * nrows), sharey=True)
        axes = np.array(axes).flatten()
        
        for idx, region in enumerate(regions_individual):
            ax = axes[idx]
            subset = df_plot[df_plot["region"] == region].sort_values("week")
            ax.plot(subset["week"], subset["region_avg_wind_speed"], 
                   linewidth=1, color="steelblue", alpha=0.7)
            ax.set_title(region, fontsize=9)
            ax.set_xlabel("Date", fontsize=8)
            ax.set_ylabel("Wind Speed (m/s)", fontsize=8)
            ax.tick_params(labelsize=7)
            ax.grid(alpha=0.3)
        
        # Hide unused subplots
        for idx in range(len(regions_individual), len(axes)):
            axes[idx].axis("off")
        
        fig.suptitle(f"Wind Speed Time Series by Region ({selected_radius})", fontsize=14, y=1.0)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"fig_wind_timeseries_by_region_{selected_radius}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)
        print(f"  Saved fig_wind_timeseries_by_region_{selected_radius}.png")


def plot_summary_statistics(region_wind):
    """Create summary statistics table and visualization."""
    print("\nCreating summary statistics...")
    
    # Use a representative radius
    radius_options = ["300km", "sigma", "150km"]
    selected_radius = None
    for r in radius_options:
        if r in region_wind["radius_label"].unique():
            selected_radius = r
            break
    
    if selected_radius is None:
        selected_radius = region_wind["radius_label"].unique()[0]
    
    df_plot = region_wind[region_wind["radius_label"] == selected_radius].copy()
    df_plot = df_plot.dropna(subset=["region_avg_wind_speed"])
    
    # Summary statistics by region
    summary = (
        df_plot.groupby("region")["region_avg_wind_speed"]
        .agg(["count", "mean", "std", "min", "max", "median"])
        .round(3)
    )
    summary.columns = ["Count", "Mean", "Std", "Min", "Max", "Median"]
    summary = summary.sort_values("Mean", ascending=False)
    
    # Save as CSV
    summary.to_csv(REPORTS_DIR / f"summary_statistics_wind_{selected_radius}.csv")
    print(f"  Saved summary_statistics_wind_{selected_radius}.csv")
    
    # Visualize summary statistics
    fig, axes = plt.subplots(2, 3, figsize=(15, 8))
    axes = axes.flatten()
    
    metrics = ["Mean", "Std", "Min", "Max", "Median", "Count"]
    for idx, metric in enumerate(metrics):
        ax = axes[idx]
        summary_sorted = summary.sort_values(metric, ascending=False)
        bars = ax.barh(range(len(summary_sorted)), summary_sorted[metric], color="steelblue", alpha=0.7)
        ax.set_yticks(range(len(summary_sorted)))
        ax.set_yticklabels(summary_sorted.index, fontsize=8)
        ax.set_xlabel(metric)
        ax.set_title(f"{metric} by Region")
        ax.grid(alpha=0.3, axis="x")
        
        # Add value labels
        for i, (bar, val) in enumerate(zip(bars, summary_sorted[metric])):
            ax.text(val, i, f" {val:.2f}", va="center", fontsize=7)
    
    fig.suptitle(f"Wind Speed Summary Statistics by Region ({selected_radius})", fontsize=14, y=1.0)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / f"fig_summary_statistics_{selected_radius}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved fig_summary_statistics_{selected_radius}.png")


def main():
    if not WIND_WEEKLY_PATH.exists():
        print(f"Missing {WIND_WEEKLY_PATH}. Run B01 first.")
        return

    wind_weekly, regions_df, util_weekly = load_inputs()

    grid = wind_weekly[["lat", "lon"]].drop_duplicates().reset_index(drop=True)
    grid["grid_id"] = grid.index
    wind_weekly = wind_weekly.merge(grid, on=["lat", "lon"], how="left")

    results = []
    for _, region_row in regions_df.iterrows():
        region_name = region_row["region"]
        lat_c = region_row.get("lat_center")
        lon_c = region_row.get("lon_center")
        if pd.isna(lat_c) or pd.isna(lon_c):
            continue
        radii = compute_dynamic_radii(region_row)
        distances = haversine_km(lat_c, lon_c, grid["lat"].values, grid["lon"].values)
        for label, radius_km in radii:
            mask = distances <= radius_km
            if not mask.any():
                continue
            grid_ids = grid.loc[mask, "grid_id"]
            subset = wind_weekly[wind_weekly["grid_id"].isin(grid_ids)]
            agg = (
                subset.groupby("week")[["avg_wind_speed", "avg_uwnd", "avg_vwnd"]]
                .mean()
                .reset_index()
                .rename(columns={
                    "avg_wind_speed": "region_avg_wind_speed",
                    "avg_uwnd": "region_avg_uwnd",
                    "avg_vwnd": "region_avg_vwnd"
                })
            )
            agg["region"] = region_name
            agg["radius_label"] = label
            agg["radius_km"] = radius_km
            results.append(agg)
        print(f"  Processed region {region_name} with {len(radii)} radii.")

    if not results:
        print("No region wind features computed. Exiting.")
        return

    region_wind = pd.concat(results, ignore_index=True)
    region_wind = region_wind.merge(util_weekly, on=["week", "region"], how="left")

    # Aggregate across all regions for comparison
    agg_all = (
        region_wind.groupby(["week", "radius_label", "radius_km"], as_index=False)
        [["region_avg_wind_speed", "region_avg_uwnd", "region_avg_vwnd", "op_util_rate"]]
        .mean()
    )
    agg_all["region"] = "ALL"
    region_wind = pd.concat([region_wind, agg_all], ignore_index=True)

    region_wind = region_wind.sort_values(["region", "radius_label", "week"])
    
    # Create exploratory plots
    print("\n" + "=" * 80)
    print("CREATING EXPLORATORY PLOTS")
    print("=" * 80)
    plot_wind_distributions(region_wind)
    plot_wind_timeseries(region_wind)
    plot_summary_statistics(region_wind)
    
    # Save final dataset
    region_wind.to_parquet(OUTPUT_PATH, index=False)
    print(f"\nSaved region wind weekly features -> {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
