#!/usr/bin/env python3
"""
Load NOAA global average wind NetCDF files (uwnd + vwnd) and build long-form
and weekly aggregated parquet datasets for downstream refinery analysis.
"""
import gc
import re
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

# Ensure utils is on path for to_week_fri helper
import sys
sys.path.insert(0, str(Path(__file__).parent))
from utils import to_week_fri  # pylint: disable=wrong-import-position

DATA_DIR = Path(__file__).parent.parent / "data"
WIND_DIR = DATA_DIR / "avg_wind"
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

LONG_PATH = ARTIFACTS_DIR / "wind_speed_long.parquet"
WEEKLY_PATH = ARTIFACTS_DIR / "wind_speed_weekly.parquet"


def discover_files():
    files = sorted([p for p in WIND_DIR.glob("*.nc") if p.is_file()])
    year_groups = {}
    for path in files:
        match = re.search(r"(19|20)\d{2}", path.name)
        if not match:
            continue
        year = match.group(0)
        comp = "uwnd" if "uwnd" in path.name.lower() else "vwnd"
        year_groups.setdefault(year, {})[comp] = path
    return year_groups


def load_component(path: Path) -> pd.DataFrame:
    try:
        ds = xr.open_dataset(path)
        var_name = [name for name in ds.data_vars if name != "time_bnds"][0]
        arr = ds[var_name]
        
        # Handle level dimension - select first level if it exists
        if "level" in arr.dims:
            # Get the first level value
            level_val = arr.coords["level"].values[0]
            arr = arr.sel(level=level_val)
        
        # Rename dimensions to standard names
        dim_map = {}
        for dim in arr.dims:
            dlow = dim.lower()
            if dlow in {"latitude", "latitudes"}:
                dim_map[dim] = "lat"
            elif dlow in {"longitude", "longitudes"}:
                dim_map[dim] = "lon"
            elif dlow == "time":
                dim_map[dim] = "time"
        
        if dim_map:
            arr = arr.rename(dim_map)
        
        # Convert to dataframe
        df = arr.to_dataframe().reset_index()
        ds.close()
        
        # Rename the data variable column
        df = df.rename(columns={var_name: var_name.lower()})
        
        # Drop level column if it exists (shouldn't after sel, but just in case)
        if "level" in df.columns:
            df = df.drop(columns=["level"])
        
        expected_cols = {"time", "lat", "lon"}
        if not expected_cols.issubset(df.columns):
            missing = expected_cols - set(df.columns)
            print(f"    Warning: {path.name} missing columns {missing}, skipping.")
            return pd.DataFrame()
        return df
    except Exception as exc:  # pylint: disable=broad-except
        print(f"    Warning: failed to open {path.name}: {exc}")
        return pd.DataFrame()


def build_year_dataframe(year: str, files: dict) -> pd.DataFrame:
    if "uwnd" not in files or "vwnd" not in files:
        print(f"  Skipping {year}: missing component(s)")
        return pd.DataFrame()
    print(f"  Processing {year}...")
    df_u = load_component(files["uwnd"])
    df_v = load_component(files["vwnd"])
    if df_u.empty or df_v.empty:
        print(f"  Skipping {year}: unable to load both components.")
        return pd.DataFrame()
    
    # Merge efficiently - sort by keys for faster merge
    df_u = df_u.sort_values(["time", "lat", "lon"]).reset_index(drop=True)
    df_v = df_v.sort_values(["time", "lat", "lon"]).reset_index(drop=True)
    
    merged = df_u.merge(df_v, on=["time", "lat", "lon"], how="inner", suffixes=("_u", "_v"))
    merged = merged.rename(columns={"uwnd": "uwnd", "vwnd": "vwnd"})
    
    # Clean up intermediate dataframes
    del df_u, df_v
    gc.collect()
    
    merged["time"] = pd.to_datetime(merged["time"])
    merged["wind_speed"] = np.sqrt(merged["uwnd"] ** 2 + merged["vwnd"] ** 2)
    merged["source_year"] = int(year)
    return merged[["time", "lat", "lon", "uwnd", "vwnd", "wind_speed", "source_year"]]


def main():
    print("=" * 80)
    print("LOADING NOAA AVERAGE WIND DATA")
    print("=" * 80)

    year_groups = discover_files()
    if not year_groups:
        print("No NetCDF files found. Exiting.")
        return

    # Process years in batches to avoid memory issues
    processed_years = []
    batch_size = 5
    batch_frames = []
    
    years_to_process = [y for y in sorted(year_groups.keys()) if int(y) >= 2000]
    
    for i, year in enumerate(years_to_process):
        df_year = build_year_dataframe(year, year_groups[year])
        if df_year.empty:
            continue
        
        batch_frames.append(df_year)
        processed_years.append(year)
        
        # Write batch when it reaches batch_size or at the end
        if len(batch_frames) >= batch_size or i == len(years_to_process) - 1:
            batch_df = pd.concat(batch_frames, ignore_index=True)
            
            if LONG_PATH.exists():
                # Append to existing file
                existing = pd.read_parquet(LONG_PATH)
                combined = pd.concat([existing, batch_df], ignore_index=True)
                combined.to_parquet(LONG_PATH, index=False)
                del existing, combined
            else:
                # First write
                batch_df.to_parquet(LONG_PATH, index=False)
            
            print(f"    Saved batch: {processed_years[-len(batch_frames):]} ({len(batch_df):,} rows)")
            batch_frames = []
            del batch_df
            gc.collect()  # Force garbage collection
    
    if not processed_years:
        print("No yearly datasets created. Exiting.")
        return

    # Final sort and rewrite
    print(f"\nFinalizing long dataset ({len(processed_years)} years)...")
    wind_long = pd.read_parquet(LONG_PATH)
    wind_long = wind_long.sort_values("time").reset_index(drop=True)
    print(f"  Long rows: {len(wind_long):,} "
          f"({wind_long['time'].min()} to {wind_long['time'].max()})")
    wind_long.to_parquet(LONG_PATH, index=False)
    print(f"  Saved long tape -> {LONG_PATH}")

    print("\nAggregating to weekly grid (W-FRI)...")
    wind_long["week"] = to_week_fri(wind_long["time"])
    wind_long["week"] = pd.to_datetime(wind_long["week"].dt.date)

    wind_weekly = (
        wind_long
        .groupby(["week", "lat", "lon"], as_index=False)[["uwnd", "vwnd", "wind_speed"]]
        .mean()
        .rename(columns={
            "uwnd": "avg_uwnd",
            "vwnd": "avg_vwnd",
            "wind_speed": "avg_wind_speed"
        })
    )
    print(f"  Weekly rows: {len(wind_weekly):,} weeks={wind_weekly['week'].nunique()}")
    wind_weekly.to_parquet(WEEKLY_PATH, index=False)
    print(f"  Saved weekly grid -> {WEEKLY_PATH}")

    print("\nDONE.")


if __name__ == "__main__":
    main()
