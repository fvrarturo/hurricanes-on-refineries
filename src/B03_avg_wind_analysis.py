#!/usr/bin/env python3
"""
Visualization and regression analysis of refinery utilization vs. regional wind speed.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

import sys
sys.path.insert(0, str(Path(__file__).parent))
from utils import build_event_window  # pylint: disable=wrong-import-position


ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REPORTS_DIR = Path(__file__).parent.parent / "reports" / "avg_wind_analysis"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

DATA_PATH = ARTIFACTS_DIR / "refinery_region_wind_weekly.parquet"

print("=" * 80)
print("AVERAGE WIND ANALYSIS")
print("=" * 80)


def load_data():
    if not DATA_PATH.exists():
        raise FileNotFoundError(f"{DATA_PATH} not found. Run B02 first.")
    df = pd.read_parquet(DATA_PATH)
    df["week"] = pd.to_datetime(df["week"])
    df = df.sort_values(["region", "radius_label", "week"])
    return df


def plot_util_vs_wind(df, radius_type="radius"):
    """
    Plot utilization vs wind speed, merging all radii or sigma thresholds.
    radius_type: "radius" for km-based radii, "sigma" for sigma-based
    """
    if radius_type == "radius":
        # Filter to radius-based labels (km)
        radius_labels = sorted([r for r in df["radius_label"].unique() if "km" in r])
        plot_name = "radius"
    else:
        # Filter to sigma-based labels - use only "sigma" (exclude "2sigma" and other variants)
        if "sigma" not in df["radius_label"].unique():
            return
        radius_labels = ["sigma"]  # Only use "sigma", not "2sigma"
        plot_name = "sigma"
    
    if not radius_labels:
        return
    
    # Get all regions including "ALL", but put "ALL" at the end
    all_regions = sorted([r for r in df["region"].unique() if r != "ALL"])
    if "ALL" in df["region"].unique():
        all_regions.append("ALL")
    
    if not all_regions:
        return
    
    ncols = 3
    nrows = (len(all_regions) + ncols - 1) // ncols
    fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 4 * nrows), sharex=False, sharey=False)
    axes = np.array(axes).flatten()
    
    # Color palette for different radii/sigma
    colors = plt.cm.tab10(np.linspace(0, 1, len(radius_labels)))
    
    for idx, region in enumerate(all_regions):
        ax = axes[idx]
        
        # Plot multiple lines for different radii/sigma
        for radius_idx, radius_label in enumerate(radius_labels):
            df_radius = df[df["radius_label"] == radius_label]
            subset = df_radius[df_radius["region"] == region].dropna(subset=["region_avg_wind_speed", "op_util_rate"])
            
            if subset.empty:
                continue
            
            color = colors[radius_idx]
            alpha = 0.4 if region == "ALL" else 0.5
            size = 12 if region == "ALL" else 10
            
            ax.scatter(subset["region_avg_wind_speed"], subset["op_util_rate"], 
                      s=size, alpha=alpha, color=color, label=radius_label)
        
        title = f"{region} - All {plot_name.title()}" if region == "ALL" else region
        ax.set_title(title, fontsize=10)
        ax.set_xlabel("Avg Wind Speed (m/s)")
        ax.set_ylabel("Utilization (%)")
        ax.grid(alpha=0.3)
        if region == "ALL":
            ax.legend(fontsize=8, loc="best")
    
    # Hide unused subplots
    for idx in range(len(all_regions), len(axes)):
        axes[idx].axis("off")
    
    fig.suptitle(f"Utilization vs Wind Speed by Region (All {plot_name.title()})", fontsize=14, y=1.0)
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / f"fig_util_vs_wind_{plot_name}.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved fig_util_vs_wind_{plot_name}.png")


def regress_util_vs_wind(radius_label, df_radius):
    try:
        import statsmodels.api as sm
    except ImportError:
        print("  statsmodels not available; skipping regression.")
        return

    regression_rows = []
    for region in df_radius["region"].unique():
        subset = df_radius[df_radius["region"] == region].dropna(subset=["region_avg_wind_speed", "op_util_rate"])
        if len(subset) < 20:
            continue
        X = sm.add_constant(subset["region_avg_wind_speed"])
        y = subset["op_util_rate"]
        model = sm.OLS(y, X).fit()
        regression_rows.append({
            "radius_label": radius_label,
            "region": region,
            "beta_wind": model.params["region_avg_wind_speed"],
            "beta_const": model.params["const"],
            "r_squared": model.rsquared,
            "n_obs": len(subset)
        })

    if regression_rows:
        df_reg = pd.DataFrame(regression_rows)
        df_reg.to_csv(REPORTS_DIR / f"regression_summary_{radius_label}.csv", index=False)
        print(f"  Saved regression_summary_{radius_label}.csv")


def high_wind_event_plot(df, radius_type="radius", threshold=2.0, window=4):
    """
    Create event study plots, merging all radii or sigma thresholds.
    radius_type: "radius" for km-based radii, "sigma" for sigma-based
    For sigma: threshold is ignored, uses 1sigma, 2sigma, 3sigma
    """
    if radius_type == "radius":
        radius_labels = sorted([r for r in df["radius_label"].unique() if "km" in r])
        plot_name = "radius"
        thresholds = [threshold]  # Use single threshold for radius
    else:
        # For sigma, use only "sigma" (exclude "2sigma" and other variants)
        if "sigma" not in df["radius_label"].unique():
            return
        radius_labels = ["sigma"]  # Only use "sigma", not "2sigma"
        plot_name = "sigma"
        # Always use 1sigma, 2sigma, 3sigma, 4sigma, 5sigma thresholds for sigma plots
        thresholds = [1.0, 2.0, 3.0, 4.0, 5.0]
    
    if not radius_labels:
        return
    
    regions = sorted([r for r in df["region"].unique() if r != "ALL"])
    # For sigma, use colors for thresholds; for radius, use colors for radius_labels
    if radius_type == "sigma":
        colors = plt.cm.viridis(np.linspace(0.2, 0.8, len(thresholds)))  # Different colors for thresholds
    else:
        colors = plt.cm.tab10(np.linspace(0, 1, len(radius_labels)))  # Different colors for radii
    
    # Create individual plot for "ALL" region with multiple radii/thresholds
    if "ALL" in df["region"].unique():
        fig_all, ax1_all = plt.subplots(figsize=(9, 5))
        ax2_all = ax1_all.twinx()
        
        for radius_label in radius_labels:
            df_radius = df[df["radius_label"] == radius_label]
            subset_all = df_radius[df_radius["region"] == "ALL"].dropna(subset=["region_avg_wind_speed", "op_util_rate"]).copy()
            
            if subset_all.empty or subset_all["region_avg_wind_speed"].std() == 0:
                continue
            
            # Calculate wind_z once before threshold loop
            subset_all["wind_z"] = (subset_all["region_avg_wind_speed"] - subset_all["region_avg_wind_speed"].mean()) / subset_all["region_avg_wind_speed"].std()
            
            # For sigma, use multiple thresholds; for radius, use single threshold
            if radius_type == "sigma":
                thresh_list = thresholds
            else:
                thresh_list = [threshold]
            
            for thresh_idx, thresh in enumerate(thresh_list):
                events_all = subset_all[subset_all["wind_z"] >= thresh]["week"]
                
                # Lower minimum for higher thresholds (they're rarer)
                # For sigma: require at least 1 event (very permissive for rare events)
                # For radius: require at least 5 events
                min_events = 1 if radius_type == "sigma" else 5
                if len(events_all) < min_events:
                    continue
                
                event_weeks_all = pd.Series(events_all.values, index=[f"ALL_{radius_label}_{thresh}_{i}" for i in range(len(events_all))])
                window_df_all = build_event_window(event_weeks_all, k=window)
                window_df_all = window_df_all.rename(columns={"event_id": "event_key"})
                window_df_all = window_df_all.merge(subset_all[["week", "op_util_rate", "region_avg_wind_speed"]], on="week", how="left")
                profile_all = window_df_all.groupby("rel_week")[["op_util_rate", "region_avg_wind_speed"]].mean().reset_index()
                
                # For sigma, use threshold-based colors; for radius, use radius-based colors
                if radius_type == "sigma":
                    color = colors[thresh_idx]
                    label = f"{radius_label} (z≥{thresh})"
                else:
                    radius_idx = radius_labels.index(radius_label)
                    color = colors[radius_idx]
                    label = radius_label
                
                ax1_all.plot(profile_all["rel_week"], profile_all["op_util_rate"], 
                           "-o", color=color, markersize=4, linewidth=1.5, 
                           label=f"Util: {label}", alpha=0.8)
                ax2_all.plot(profile_all["rel_week"], profile_all["region_avg_wind_speed"], 
                           "--s", color=color, markersize=3, linewidth=1.5, 
                           alpha=0.6)
        
        ax1_all.axvline(0, color="red", linestyle="--", linewidth=1)
        ax1_all.set_xlabel("Weeks relative to event")
        ax1_all.set_ylabel("Utilization (%)", color="tab:blue")
        ax1_all.tick_params(axis="y", labelcolor="tab:blue")
        ax2_all.set_ylabel("Avg wind speed (m/s)", color="tab:orange")
        ax2_all.tick_params(axis="y", labelcolor="tab:orange")
        
        title_suffix = f"z≥{','.join(map(str, thresholds))}" if radius_type == "sigma" else f"z≥{threshold}"
        fig_all.suptitle(f"ALL - High Wind Event Study (All {plot_name.title()}, {title_suffix})")
        ax1_all.legend(fontsize=8, loc="best")
        fig_all.tight_layout()
        fname_all = REPORTS_DIR / f"fig_event_study_{plot_name}_ALL.png"
        plt.savefig(fname_all, dpi=150, bbox_inches="tight")
        plt.close(fig_all)
        print(f"  Saved {fname_all}")
    
    # Create large subplot figure for all individual regions with multiple radii/thresholds
    valid_regions = []
    region_profiles = {}  # {region: {radius_label: profile}}
    
    for region in regions:
        region_profiles[region] = {}
        for radius_label in radius_labels:
            df_radius = df[df["radius_label"] == radius_label]
            subset = df_radius[df_radius["region"] == region].dropna(subset=["region_avg_wind_speed", "op_util_rate"]).copy()
            
            if subset.empty or subset["region_avg_wind_speed"].std() == 0:
                continue
            
            # Calculate wind_z once before threshold loop
            subset["wind_z"] = (subset["region_avg_wind_speed"] - subset["region_avg_wind_speed"].mean()) / subset["region_avg_wind_speed"].std()
            
            # For sigma, use multiple thresholds; for radius, use single threshold
            if radius_type == "sigma":
                thresh_list = thresholds
            else:
                thresh_list = [threshold]
            
            for thresh_idx, thresh in enumerate(thresh_list):
                events = subset[subset["wind_z"] >= thresh]["week"]
                
                # Lower minimum for higher thresholds (they're rarer)
                # For sigma: require at least 1 event (very permissive for rare events)
                # For radius: require at least 5 events
                min_events = 1 if radius_type == "sigma" else 5
                if len(events) < min_events:
                    continue
                
                event_weeks = pd.Series(events.values, index=[f"{region}_{radius_label}_{thresh}_{i}" for i in range(len(events))])
                window_df = build_event_window(event_weeks, k=window)
                window_df = window_df.rename(columns={"event_id": "event_key"})
                window_df = window_df.merge(subset[["week", "op_util_rate", "region_avg_wind_speed"]], on="week", how="left")
                profile = window_df.groupby("rel_week")[["op_util_rate", "region_avg_wind_speed"]].mean().reset_index()
                
                key = f"{radius_label}_z{thresh}"
                region_profiles[region][key] = profile
        
        if region_profiles[region]:
            valid_regions.append(region)
    
    if not valid_regions:
        return
    
    # Create large subplot figure
    ncols = 3
    nrows = (len(valid_regions) + ncols - 1) // ncols
    fig, axes = plt.subplots(nrows, ncols, figsize=(6 * ncols, 4 * nrows))
    axes = np.array(axes).flatten()
    
    for idx, region in enumerate(valid_regions):
        ax = axes[idx]
        ax1 = ax
        ax2 = ax1.twinx()
        
        # Plot multiple lines for different radii/thresholds
        for radius_label in radius_labels:
            if radius_type == "sigma":
                thresh_list = thresholds
            else:
                thresh_list = [threshold]
            
            for thresh_idx, thresh in enumerate(thresh_list):
                key = f"{radius_label}_z{thresh}"
                if key not in region_profiles[region]:
                    continue
                
                profile = region_profiles[region][key]
                
                # For sigma, use threshold-based colors; for radius, use radius-based colors
                if radius_type == "sigma":
                    color = colors[thresh_idx]
                    label = f"{radius_label} (z≥{thresh})"
                else:
                    radius_idx = radius_labels.index(radius_label)
                    color = colors[radius_idx]
                    label = radius_label
                
                ax1.plot(profile["rel_week"], profile["op_util_rate"], 
                        "-o", color=color, markersize=3, linewidth=1.2, 
                        label=label, alpha=0.8)
                ax2.plot(profile["rel_week"], profile["region_avg_wind_speed"], 
                        "--s", color=color, markersize=2, linewidth=1.2, 
                        alpha=0.6)
        
        ax1.axvline(0, color="red", linestyle="--", linewidth=1, alpha=0.7)
        ax1.set_xlabel("Weeks relative to event", fontsize=9)
        ax1.set_ylabel("Utilization (%)", color="tab:blue", fontsize=9)
        ax1.tick_params(axis="y", labelcolor="tab:blue", labelsize=8)
        ax1.tick_params(axis="x", labelsize=8)
        ax1.set_title(region, fontsize=10, fontweight="bold")
        ax1.grid(alpha=0.3)
        ax2.set_ylabel("Avg wind speed (m/s)", color="tab:orange", fontsize=9)
        ax2.tick_params(axis="y", labelcolor="tab:orange", labelsize=8)
        
        # Add legend for first subplot only
        if idx == 0:
            ax1.legend(fontsize=7, loc="best", ncol=1)
    
    # Hide unused subplots
    for idx in range(len(valid_regions), len(axes)):
        axes[idx].axis("off")
    
    title_suffix = f"z≥{','.join(map(str, thresholds))}" if radius_type == "sigma" else f"z≥{threshold}"
    fig.suptitle(f"High Wind Event Study by Region (All {plot_name.title()}, {title_suffix})", fontsize=14, y=1.0)
    fig.tight_layout()
    fname = REPORTS_DIR / f"fig_event_study_{plot_name}_by_region.png"
    plt.savefig(fname, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"  Saved {fname}")


def main():
    df = load_data()
    
    # Separate radius-based and sigma-based analyses
    radius_labels = sorted([r for r in df["radius_label"].unique() if "km" in r])
    sigma_labels = sorted([r for r in df["radius_label"].unique() if "sigma" in r])
    
    # Plot utilization vs wind (merged plots)
    print("\nCreating merged utilization vs wind plots...")
    if radius_labels:
        plot_util_vs_wind(df, radius_type="radius")
    if sigma_labels:
        plot_util_vs_wind(df, radius_type="sigma")
    
    # Regression analysis (still per radius/sigma)
    print("\nRunning regression analysis...")
    all_labels = radius_labels + sigma_labels
    for radius in all_labels:
        df_radius = df[df["radius_label"] == radius]
        regress_util_vs_wind(radius, df_radius)
    
    # Event study plots (merged)
    print("\nCreating merged event study plots...")
    if radius_labels:
        high_wind_event_plot(df, radius_type="radius", threshold=2.0)
    if sigma_labels:
        high_wind_event_plot(df, radius_type="sigma", threshold=2.0)  # threshold ignored for sigma


if __name__ == "__main__":
    main()
