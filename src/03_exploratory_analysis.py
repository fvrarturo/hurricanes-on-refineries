#!/usr/bin/env python3
"""
Initial exploratory analysis of refinery data with hurricane exposure.
Uses Refinery_Region level data for granular region-by-region analysis.
Focuses on refinery utilization, prices, and hurricane events (weather analysis in separate file).
"""
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import math
from pathlib import Path
from datetime import datetime
import sys

# Add src to path for utils
sys.path.insert(0, str(Path(__file__).parent))
from utils import load_refinery_locations, get_gulf_regions, to_week_fri

# Paths
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REPORTS_DIR = Path(__file__).parent.parent / "reports" / "initial_exploratory_analysis"
DATA_DIR = Path(__file__).parent.parent / "data"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

print("=" * 80)
print("INITIAL EXPLORATORY ANALYSIS (Refinery_Region Level)")
print("=" * 80)

# ============================================================================
# Step 1: Load Data
# ============================================================================
print("\n1. Loading data...")

# Load refinery data at Refinery_Region level
refinery_weekly = pd.read_parquet(ARTIFACTS_DIR / "refinery_regions_weekly.parquet")
refinery_weekly["date"] = pd.to_datetime(refinery_weekly["date"])

# Filter to Gulf Coast regions (PADD 3) for hurricane analysis
gulf_regions_list = refinery_weekly[refinery_weekly["padd"] == "PADD3"]["region"].unique()
print(f"  Found {len(gulf_regions_list)} Gulf Coast Refinery_Regions: {sorted(gulf_regions_list)}")

# Load prices
prices = pd.read_parquet(ARTIFACTS_DIR / "prices_clean.parquet")
prices["date"] = pd.to_datetime(prices["date"])

# Load event tape
event_tape = pd.read_csv(ARTIFACTS_DIR / "event_tape.csv")
event_tape["landfall_date"] = pd.to_datetime(event_tape["landfall_date"])
event_tape["event_week"] = pd.to_datetime(event_tape["event_week"])

# Load panel data
panel = pd.read_csv(ARTIFACTS_DIR / "panel_refinery_prices.csv")
panel["week"] = pd.to_datetime(panel["week"])
panel["event_week"] = pd.to_datetime(panel["event_week"])

# Load region bounds - prefer weighted locations if available
region_bounds, using_weighted = load_refinery_locations(ARTIFACTS_DIR)
if using_weighted:
    print("  Using production-weighted refinery locations...")
else:
    print("  Using region-based refinery locations...")

print(f"  Refinery data: {len(refinery_weekly)} rows, {refinery_weekly['region'].nunique()} regions")
print(f"  Date range: {refinery_weekly['date'].min()} to {refinery_weekly['date'].max()}")
print(f"  Gulf Coast regions: {len(gulf_regions_list)}")
print(f"  Price data: {len(prices)} rows, {prices['product'].nunique()} products, {prices['date'].min()} to {prices['date'].max()}")
print(f"  Events: {len(event_tape)} Gulf Coast hurricanes")
print(f"  Panel: {len(panel)} rows")

# ============================================================================
# Step 2: Sanity Checks & Summary Stats
# ============================================================================
print("\n2. Sanity checks and summary stats...")

# Filter to 2000-2025 for focus period
start_date = pd.Timestamp("2000-01-01")
end_date = pd.Timestamp("2025-12-31")

refinery_2000 = refinery_weekly[
    (refinery_weekly["date"] >= start_date) & 
    (refinery_weekly["date"] <= end_date)
].copy()

# Filter to Gulf Coast regions for hurricane-focused analysis
refinery_2000_gulf = refinery_2000[refinery_2000["padd"] == "PADD3"].copy()

prices_2000 = prices[
    (prices["date"] >= start_date) & 
    (prices["date"] <= end_date)
].copy()

# Create utilization data - keep region-level granularity
util_data = refinery_2000_gulf[refinery_2000_gulf["metric"] == "Op_Util_Rate"].copy()
util_data = util_data.rename(columns={"value": "utilization"})

# Create price wide format (handle duplicates by taking mean) and keep all products (daily)
prices_agg = prices_2000.groupby(["date", "product"])["price"].mean().reset_index()
prices_wide_daily = prices_agg.pivot(index="date", columns="product", values="price")
price_columns_daily = list(prices_wide_daily.columns)
price_counts_daily = prices_wide_daily.notna().sum().sort_values(ascending=False)

# Create weekly price matrix for regression/merging
prices_weekly_long = prices_2000.copy()
prices_weekly_long["week"] = to_week_fri(prices_weekly_long["date"])
prices_weekly_long["week"] = pd.to_datetime(prices_weekly_long["week"].dt.date)
prices_weekly_agg = prices_weekly_long.groupby(["week", "product"])["price"].mean().reset_index()
prices_wide_weekly = prices_weekly_agg.pivot(index="week", columns="product", values="price").reset_index()
price_columns_weekly = [col for col in prices_wide_weekly.columns if col != "week"]
prices_wide_weekly_values = prices_wide_weekly.set_index("week")
price_counts_weekly = prices_wide_weekly_values.notna().sum().sort_values(ascending=False)

# Sanity check plots
fig, axes = plt.subplots(2, 2, figsize=(15, 12))

# Time coverage - active regions
region_counts = util_data.groupby("date")["region"].nunique()
axes[0, 0].plot(region_counts.index, region_counts.values, linewidth=1.5, color="steelblue")
axes[0, 0].set_xlabel("Date", fontsize=11)
axes[0, 0].set_ylabel("Number of Regions", fontsize=11)
axes[0, 0].set_title(f"Time Coverage: Active Refinery_Regions (Max: {region_counts.max()})", fontsize=12)
axes[0, 0].grid(alpha=0.3)

# Utilization over time - by region
util_summary = util_data.groupby("date")["utilization"].mean()
util_by_region = util_data.groupby(["date", "region"])["utilization"].mean().reset_index()

axes[0, 1].plot(util_summary.index, util_summary.values, linewidth=2, color="darkblue", label="Average")
# Plot individual regions with transparency
for region in util_by_region["region"].unique():
    region_data = util_by_region[util_by_region["region"] == region]
    axes[0, 1].plot(region_data["date"], region_data["utilization"], 
                   linewidth=0.8, alpha=0.3, color="gray")
axes[0, 1].set_xlabel("Date", fontsize=11)
axes[0, 1].set_ylabel("Utilization Rate (%)", fontsize=11)
axes[0, 1].set_title(f"Gulf Coast Utilization Over Time\n{len(util_by_region['region'].unique())} Regions, N = {len(util_data)} obs", fontsize=12)
axes[0, 1].legend(fontsize=9)
axes[0, 1].grid(alpha=0.3)

# Price sanity (overlay top products)
axes[1, 0].set_xlabel("Date", fontsize=11)
axes[1, 0].set_ylabel("Price ($/unit)", fontsize=11)
axes[1, 0].set_title("Price Series (All Products)", fontsize=12)
if price_columns_daily:
    for col in price_columns_daily:
        series = prices_wide_daily[col].dropna()
        if len(series) == 0:
            continue
        axes[1, 0].plot(series.index, series.values, linewidth=1.0, alpha=0.7, label=str(col))
    axes[1, 0].legend(fontsize=7, ncol=2)
else:
    axes[1, 0].text(0.5, 0.5, "No price data available", ha="center", va="center", transform=axes[1, 0].transAxes)
axes[1, 0].grid(alpha=0.3)

# Utilization distribution
axes[1, 1].hist(util_data["utilization"].dropna(), bins=50, alpha=0.7, color="steelblue", edgecolor="black")
axes[1, 1].axvline(util_data["utilization"].median(), color="red", linestyle="--", linewidth=2, label=f"Median: {util_data['utilization'].median():.1f}%")
axes[1, 1].set_xlabel("Utilization Rate (%)", fontsize=11)
axes[1, 1].set_ylabel("Frequency", fontsize=11)
axes[1, 1].set_title(f"Distribution of Utilization (N = {util_data['utilization'].notna().sum()})", fontsize=12)
axes[1, 1].legend(fontsize=9)
axes[1, 1].grid(alpha=0.3, axis="y")

plt.tight_layout()
plt.savefig(REPORTS_DIR / "fig_data_sanity.png", dpi=150, bbox_inches="tight")
plt.close()
print(f"  Saved: {REPORTS_DIR / 'fig_data_sanity.png'}")

# Additional multi-plot price figure (all products)
if price_columns_daily:
    cols_per_row = 3
    rows = math.ceil(len(price_columns_daily) / cols_per_row)
    fig_prices, axes_prices = plt.subplots(rows, cols_per_row, figsize=(5 * cols_per_row, 3 * rows), sharex=False)
    axes_prices = axes_prices.flatten()
    for idx, col in enumerate(price_columns_daily):
        ax = axes_prices[idx]
        series = prices_wide_daily[col].dropna()
        ax.plot(series.index, series.values, linewidth=1.2, color="steelblue")
        ax.set_title(str(col), fontsize=10)
        ax.grid(alpha=0.3)
    for j in range(len(price_columns_daily), len(axes_prices)):
        axes_prices[j].axis("off")
    fig_prices.suptitle("Price Series Small Multiples (All Products)", fontsize=14)
    fig_prices.tight_layout()
    price_plot_path = REPORTS_DIR / "fig_price_small_multiples.png"
    fig_prices.savefig(price_plot_path, dpi=150, bbox_inches="tight")
    plt.close(fig_prices)
    print(f"  Saved: {price_plot_path}")

# ============================================================================
# Step 3: Region-by-Region Analysis
# ============================================================================
print("\n3. Region-by-region analysis...")

# Use region bounds to create spatial bins for Gulf Coast
gulf_regions = get_gulf_regions(region_bounds, using_weighted)

# Create region-level weekly data (keep granularity)
util_weekly = util_data.groupby(["date", "region"])["utilization"].mean().reset_index()
util_weekly = util_weekly.rename(columns={"date": "week"})

# Also create aggregated version for comparison
util_weekly_agg = util_data.groupby("date")["utilization"].mean().reset_index()
util_weekly_agg = util_weekly_agg.rename(columns={"date": "week"})

# Merge with prices - for each region using weekly prices
merged = util_weekly.merge(prices_wide_weekly, on="week", how="inner")

# Also create aggregated merged for overall analysis
merged_agg = util_weekly_agg.merge(prices_wide_weekly, on="week", how="inner")

print(f"  Merged data: {len(merged)} region-weeks across {merged['region'].nunique()} regions")
print(f"  Aggregated merged data: {len(merged_agg)} weeks")

# ============================================================================
# Step 4: Temporal Dynamics - Correlations (Region-by-Region)
# ============================================================================
print("\n4. Temporal dynamics and correlations (by region)...")

# Calculate correlations for each region across all price products
price_cols_available_region = [col for col in price_columns_weekly if col in merged.columns]
corr_by_region = []
price_cols_available_agg = [col for col in price_columns_weekly if col in merged_agg.columns]
for region in merged["region"].unique():
    region_data = merged[merged["region"] == region]
    corr_cols = ["utilization"] + price_cols_available_region
    region_corr_data = region_data[corr_cols].dropna()
    if len(region_corr_data) > 10:
        corr_dict = {"region": region}
        for price_col in price_cols_available_region:
            if price_col in region_corr_data.columns:
                corr_value = region_corr_data["utilization"].corr(region_corr_data[price_col])
                if not np.isnan(corr_value):
                    corr_dict[price_col] = corr_value
        if len(corr_dict) > 1:
            corr_by_region.append(corr_dict)

if corr_by_region:
    corr_df = pd.DataFrame(corr_by_region).set_index("region")
    print(f"  Calculated correlations for {len(corr_df)} regions")
    
    # Overall correlation (aggregated)
    corr_cols = ["utilization"] + price_cols_available_agg
    corr_data = merged_agg[corr_cols].dropna()
    
    if len(corr_data) > 10 and len(corr_cols) > 1:
        corr_matrix = corr_data.corr()
        
        fig, ax = plt.subplots(figsize=(10, 8))
        sns.heatmap(corr_matrix, annot=True, fmt=".3f", cmap="coolwarm", center=0,
                    square=True, linewidths=0.5, cbar_kws={"shrink": 0.8}, ax=ax)
        ax.set_title(f"Correlation Matrix: Utilization vs Prices (Aggregated)\n(N = {len(corr_data)} weeks)", fontsize=14)
        plt.tight_layout()
        plt.savefig(REPORTS_DIR / "fig_correlation_matrix.png", dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {REPORTS_DIR / 'fig_correlation_matrix.png'}")
        
        for col in price_cols_available_agg:
            corr_val = corr_data["utilization"].corr(corr_data[col])
            print(f"  Overall Correlation(utilization, {col}): {corr_val:.3f}")
        
        # Plot region-by-region correlations as heatmap
        region_cols_plot = [col for col in price_cols_available_agg if col in corr_df.columns]
        if region_cols_plot:
            fig, ax = plt.subplots(figsize=(12, 6))
            sns.heatmap(corr_df[region_cols_plot].sort_index(), annot=True, fmt=".2f",
                        cmap="coolwarm", center=0, linewidths=0.5, cbar_kws={"shrink": 0.8}, ax=ax)
            ax.set_title("Region-Level Correlations: Utilization vs Top Price Series", fontsize=13)
            plt.tight_layout()
            plt.savefig(REPORTS_DIR / "fig_correlation_by_region.png", dpi=150, bbox_inches="tight")
            plt.close()
            print(f"  Saved: {REPORTS_DIR / 'fig_correlation_by_region.png'}")

# ============================================================================
# Step 5: Regional Co-movements with Prices (Region-by-Region)
# ============================================================================
print("\n5. Regional co-movements with prices (by region)...")

# Note: Event window analysis (utilization drop vs wind) moved to separate weather analysis file


# Simple regression: utilization vs all price products (aggregated and all plots in a big grid)
try:
    import statsmodels.api as sm

    # Find all price columns (weekly)
    price_cols = price_columns_weekly.copy()

    regressions = []
    min_points = 10  # only do if enough data
    plot_titles = []
    subplot_pairs = []
    for price_col in price_cols:
        reg_data = merged_agg[["utilization", price_col]].dropna()
        if len(reg_data) > min_points:
            X = sm.add_constant(reg_data["utilization"])
            y = reg_data[price_col]
            model = sm.OLS(y, X).fit()
            regressions.append({
                "price_col": price_col,
                "model": model,
                "X": X,
                "y": y,
                "reg_data": reg_data,
                "r2": model.rsquared,
                "n": len(reg_data)
            })
            plot_titles.append(f"{price_col.replace('price_','').upper()} (R²={model.rsquared:.2f}, N={len(reg_data)})")
            subplot_pairs.append((reg_data, model))

    n_products = len(regressions)
    if n_products > 0:
        ncols = min(3, n_products)
        nrows = (n_products + ncols - 1) // ncols
        big_fig, big_axes = plt.subplots(nrows, ncols, figsize=(7 * ncols, 5 * nrows))
        if n_products == 1:
            big_axes = [big_axes]
        else:
            big_axes = big_axes.flatten()

        for idx, reg in enumerate(regressions):
            ax = big_axes[idx]
            reg_data = reg["reg_data"]
            X = reg["X"]
            y = reg["y"]
            model = reg["model"]
            price_col = reg["price_col"]
            scatter_color = "steelblue"
            ax.scatter(reg_data["utilization"], reg_data[price_col], alpha=0.5, s=30, color=scatter_color)
            ax.plot(reg_data["utilization"], model.predict(X), color="red", linewidth=2, label="Fitted line")
            y_label = price_col.replace("price_", "").upper() + " Price ($/gal)"
            ax.set_xlabel("Utilization Rate (%)", fontsize=11)
            ax.set_ylabel(y_label, fontsize=11)
            ax.set_title(f"{y_label}\nR² = {model.rsquared:.3f}, N = {len(reg_data)}", fontsize=12)
            ax.legend(fontsize=9)
            ax.grid(alpha=0.3)
        # Hide unused axes
        for idx in range(n_products, len(big_axes)):
            big_axes[idx].axis('off')
        big_fig.suptitle("Simple Regression: Utilization vs Each Product Price (Aggregated)", fontsize=16, y=0.99)
        plt.tight_layout(rect=[0, 0.03, 1, 0.96])
        fname = REPORTS_DIR / "fig_utilization_vs_all_products_aggregated.png"
        plt.savefig(fname, dpi=150, bbox_inches="tight")
        plt.close()
        print(f"  Saved: {fname}")
        # Print regression summaries to console
        for reg in regressions:
            price_col = reg["price_col"]
            model = reg["model"]
            print(f"  Regression (utilization, {price_col}): R² = {model.rsquared:.4f}, beta = {model.params['utilization']:.6f}")

    # -- Region-by-region subplots for all products in one massive grid --
    # (Each product is a block: within each block, N region subplots)
    n_regions = merged["region"].nunique()
    region_list = sorted(merged["region"].unique())
    for price_col in price_cols:
        fig_title = f"Utilization vs {price_col.replace('price_','').upper()} Price by Region"
        # We'll do one grid per product
        ncols = min(3, n_regions)
        nrows = (n_regions + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=(5*ncols, 3.8*nrows), squeeze=False)
        some_data = False
        for idx, region in enumerate(region_list):
            ax = axes[idx // ncols][idx % ncols]
            region_data = merged[merged["region"] == region][["utilization", price_col]].dropna()
            if len(region_data) > min_points:
                Xr = sm.add_constant(region_data["utilization"])
                yr = region_data[price_col]
                modelr = sm.OLS(yr, Xr).fit()
                ax.scatter(region_data["utilization"], region_data[price_col], alpha=0.45, s=18, label="data")
                ax.plot(region_data["utilization"], modelr.predict(Xr), color="crimson", linewidth=1.8, label="fit")
                ax.set_xlabel("Utilization (%)", fontsize=9)
                ax.set_ylabel(price_col.replace("price_", "").upper() + " ($/gal)", fontsize=9)
                ax.set_title(f"{region[:32]}...\nR²={modelr.rsquared:.2f}", fontsize=9)
                ax.grid(alpha=0.28)
                some_data = True
            else:
                ax.axis('off')
        # Hide unused axes if any
        for idx in range(len(region_list), nrows * ncols):
            axes[idx // ncols][idx % ncols].axis('off')
        if some_data:
            plt.suptitle(fig_title, fontsize=14, y=0.99)
            plt.tight_layout(rect=[0,0,1,0.97])
            plotfile = REPORTS_DIR / f"fig_utilization_vs_{price_col}_by_region.png"
            plt.savefig(plotfile, dpi=120, bbox_inches="tight")
            plt.close()
            print(f"  Saved: {plotfile}")

except ImportError:
    print("  Warning: statsmodels not available, skipping regressions for all products.")

# ============================================================================
# Step 6: Early Findings Summary
# ============================================================================
print("\n6. Generating summary report...")

summary_text = f"""# Initial Exploration Summary

## Timeframe Analyzed
- **Period:** 2000-2025
- **Refinery data coverage:** {refinery_2000['date'].min().date()} to {refinery_2000['date'].max().date()}
- **Price data coverage:** {prices_2000['date'].min().date()} to {prices_2000['date'].max().date()}
- **Number of Gulf Coast hurricane events:** {len(event_tape)} events

## Key Statistics

### Refinery Utilization (Gulf Coast Refinery_Regions)
- **Number of regions:** {util_data['region'].nunique()}
- **Median utilization (across all regions):** {util_data['utilization'].median():.1f}%
- **Mean utilization (across all regions):** {util_data['utilization'].mean():.1f}%
- **Std deviation:** {util_data['utilization'].std():.1f}%
- **Min/Max:** {util_data['utilization'].min():.1f}% / {util_data['utilization'].max():.1f}%

### Utilization by Region
"""
for region in sorted(util_data['region'].unique()):
    region_util = util_data[util_data['region'] == region]['utilization']
    summary_text += f"- **{region}:** Mean = {region_util.mean():.1f}%, Median = {region_util.median():.1f}%, N = {len(region_util)}\n"

summary_text += """

### Price Statistics
"""

if price_counts_weekly is not None and len(price_counts_weekly) > 0:
    top_price_stats = price_counts_weekly.head(min(5, len(price_counts_weekly))).index.tolist()
    for col in top_price_stats:
        price_series = prices_wide_weekly_values[col].dropna()
        summary_text += f"- **{col}:** Mean = {price_series.mean():.3f}, Median = {price_series.median():.3f}, N = {len(price_series)}\n"
else:
    summary_text += "- No weekly price series available.\n"

summary_text += f"""
### Correlations
"""

if len(corr_data) > 10 and price_cols_available_agg:
    corr_pairs = []
    for col in price_cols_available_agg:
        if col in corr_data.columns:
            corr_val = corr_data["utilization"].corr(corr_data[col])
            if not np.isnan(corr_val):
                corr_pairs.append((col, corr_val))
    if corr_pairs:
        corr_pairs = sorted(corr_pairs, key=lambda x: abs(x[1]), reverse=True)
        summary_text += "- **Top utilization-price correlations (absolute):**\n"
        for col, val in corr_pairs[:5]:
            summary_text += f"  - {col}: {val:.3f}\n"


summary_text += f"""
## Notes
- All correlations are descriptive and non-causal.
- Event effects are calculated as changes from week -1 to week +1 relative to landfall.
- Utilization data is at Refinery_Region level (granular sub-regions within Gulf Coast).
- Analysis performed region-by-region to capture spatial heterogeneity.
- Price data is daily, aggregated to weekly for analysis.

---
*Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*
"""

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
with open(REPORTS_DIR / "exploration_summary.md", "w") as f:
    f.write(summary_text)

print(f"  Saved: {REPORTS_DIR / 'exploration_summary.md'}")

print("\n" + "=" * 80)
print("EXPLORATORY ANALYSIS COMPLETE")
print("=" * 80)
