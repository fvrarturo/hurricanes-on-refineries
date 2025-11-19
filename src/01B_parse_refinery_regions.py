#!/usr/bin/env python3
"""
Parse individual refinery CSV files to extract data at Refinery_Region level.
This script processes the separate CSV files (gross_inputs.csv, pct_utilization.csv, etc.)
and creates a clean dataset with Refinery_Region level metrics matching the names in main_refineries.csv.
"""
import pandas as pd
import numpy as np
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

# Paths
DATA_DIR = Path(__file__).parent.parent / "data"
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
REFINERIES_DIR = DATA_DIR / "Refineries"
OUTPUT_PATH = ARTIFACTS_DIR / "refinery_regions_weekly.parquet"

# File mapping
FILE_METRICS = {
    'gross_inputs.csv': 'Gross_Input',
    'pct_utilization.csv': 'Op_Util_Rate',
    'idle_capacity.csv': 'Idle',
    'operable_capacity.csv': 'Operable',
    'operating_capacity.csv': 'Operating'
}

print("=" * 80)
print("PARSING REFINERY REGION DATA FROM INDIVIDUAL CSV FILES")
print("=" * 80)

# ============================================================================
# Step 1: Load Refinery_Region names from main_refineries.csv
# ============================================================================
print("\n1. Loading Refinery_Region names from main_refineries.csv...")
main_refineries_path = ARTIFACTS_DIR / "main_refineries.csv"
if not main_refineries_path.exists():
    print(f"  Error: {main_refineries_path} not found!")
    exit(1)

main_refineries = pd.read_csv(main_refineries_path)
refinery_regions = sorted(main_refineries['Refinery_Region'].unique())
print(f"  Found {len(refinery_regions)} unique Refinery_Regions")
print(f"  Sample regions: {refinery_regions[:3]}")

# ============================================================================
# Step 2: Normalize Region Names
# ============================================================================
def normalize_region_name(col_name):
    """Normalize column name to match Refinery_Region name."""
    col_str = str(col_name).strip()
    
    # Remove common prefixes/suffixes
    col_str = col_str.replace("Percent Utilization of Refinery Operable Capacity", "")
    col_str = col_str.replace("Gross Inputs to Refineries (Thousand Barrels Per Day)", "")
    col_str = col_str.replace("Gross Inputs to Atmospheric Crude Oil Distillation Units (Thousand Barrels per Day)", "")
    col_str = col_str.replace("Idle Crude Oil Distillation Capacity  (Thousand Barrels per Day)", "")
    col_str = col_str.replace("Operable Crude Oil Distillation Capacity  (Thousand Barrels per Calendar Day)", "")
    col_str = col_str.replace("Operating Crude Oil Distillation Capacity  (Thousand Barrels per Day)", "")
    col_str = col_str.strip()
    
    # Normalize variations
    col_str = col_str.replace(" and ", ", ")  # "Indiana, Illinois, and Kentucky" -> "Indiana, Illinois, Kentucky"
    col_str = col_str.replace("Refining District", "Refinery District")  # Normalize to "Refinery District"
    col_str = col_str.replace("North Louisiana and Arkansas", "North Louisiana-Arkansas")
    col_str = col_str.replace("North Louisiana, Arkansas", "North Louisiana-Arkansas")
    col_str = col_str.replace("Oklahoma, Kansas, Missouri", "Oklahoma-Kansas-Missouri")
    
    return col_str.strip()

# ============================================================================
# Step 3: Parse Each File
# ============================================================================
print("\n2. Parsing individual CSV files...")

all_metric_data = []

for filename, metric_name in FILE_METRICS.items():
    filepath = REFINERIES_DIR / filename
    if not filepath.exists():
        print(f"  Warning: {filename} not found, skipping...")
        continue
    
    print(f"\n  Processing {filename} ({metric_name})...")
    
    try:
        # Read the file
        df = pd.read_csv(filepath)
        
        # Find Date column
        date_col = None
        for col in df.columns:
            if 'Date' in str(col) and 'date' in str(col).lower():
                date_col = col
                break
        
        # If no Date column found, check if first column is Date
        if date_col is None:
            first_col = df.columns[0]
            if 'Date' in str(first_col) or pd.api.types.is_datetime64_any_dtype(df[first_col]):
                date_col = first_col
        
        # If still no Date column, look for datetime-like columns
        if date_col is None:
            for col in df.columns:
                try:
                    test_date = pd.to_datetime(df[col].iloc[0], errors='coerce')
                    if pd.notna(test_date):
                        date_col = col
                        break
                except:
                    pass
        
        if date_col is None:
            print(f"    Warning: Could not find Date column in {filename}")
            continue
        
        # Convert date column
        df[date_col] = pd.to_datetime(df[date_col], errors='coerce')
        df = df[df[date_col].notna()].copy()
        
        if len(df) == 0:
            print(f"    Warning: No valid dates in {filename}")
            continue
        
        print(f"    Found {len(df)} rows, Date column: {date_col}")
        
        # Extract data for each Refinery_Region
        for region in refinery_regions:
            matching_col = None
            
            # Try to find matching column
            for col in df.columns:
                if col == date_col:
                    continue
                
                col_str = str(col).strip()
                normalized_col = normalize_region_name(col_str)
                
                # Check if normalized column matches region
                if normalized_col == region or col_str == region:
                    matching_col = col
                    break
                
                # Check if region is contained in column (for partial matches)
                if region in col_str or normalized_col in region or region in normalized_col:
                    matching_col = col
                    break
            
            # If still no match, try fuzzy matching with key words
            if matching_col is None:
                region_keywords = [w for w in region.split() 
                                 if len(w) > 3 and w not in ['District', 'Refinery', 'Refining', 'PADD']]
                best_match_score = 0
                for col in df.columns:
                    if col == date_col:
                        continue
                    col_str = str(col)
                    score = sum(1 for keyword in region_keywords if keyword in col_str)
                    if score > best_match_score and score >= max(1, len(region_keywords) * 0.5):
                        matching_col = col
                        best_match_score = score
            
            if matching_col:
                region_data = df[[date_col, matching_col]].copy()
                region_data = region_data.rename(columns={date_col: 'date', matching_col: 'value'})
                region_data['metric'] = metric_name
                region_data['Refinery_Region'] = region
                
                # Convert value to numeric
                region_data['value'] = pd.to_numeric(region_data['value'], errors='coerce')
                region_data = region_data[region_data['value'].notna()].copy()
                
                if len(region_data) > 0:
                    all_metric_data.append(region_data[['date', 'metric', 'Refinery_Region', 'value']])
                    print(f"      Found {len(region_data)} rows for {region}")
            else:
                print(f"      Warning: Could not find column for {region}")
        
    except Exception as e:
        print(f"    Error processing {filename}: {e}")
        import traceback
        traceback.print_exc()

# ============================================================================
# Step 4: Combine and Process
# ============================================================================
print("\n3. Combining and processing data...")

if not all_metric_data:
    print("  Error: No data extracted!")
    exit(1)

# Combine all metrics
combined_df = pd.concat(all_metric_data, ignore_index=True)
combined_df = combined_df.sort_values(['Refinery_Region', 'metric', 'date'])

print(f"  Total rows: {len(combined_df)}")
print(f"  Date range: {combined_df['date'].min()} to {combined_df['date'].max()}")
print(f"  Metrics: {sorted(combined_df['metric'].unique())}")
print(f"  Regions: {combined_df['Refinery_Region'].nunique()}")

# Remove duplicates
combined_df = combined_df.drop_duplicates(subset=['date', 'metric', 'Refinery_Region'], keep='first')

# Create weekly version (Friday week-ending) by forward-filling
print("\n4. Resampling to weekly frequency (W-FRI)...")

weekly_data = []
for (region, metric), group in combined_df.groupby(['Refinery_Region', 'metric']):
    group = group.set_index('date').sort_index()
    
    # Resample to weekly (Friday week-ending) with forward fill
    weekly_group = group['value'].resample('W-FRI').ffill().reset_index()
    weekly_group['Refinery_Region'] = region
    weekly_group['metric'] = metric
    weekly_group = weekly_group.rename(columns={'value': 'value'})
    
    weekly_data.append(weekly_group[['date', 'metric', 'Refinery_Region', 'value']])

weekly_df = pd.concat(weekly_data, ignore_index=True)
weekly_df = weekly_df.sort_values(['Refinery_Region', 'metric', 'date'])

print(f"  Weekly rows: {len(weekly_df)}")
print(f"  Date range: {weekly_df['date'].min()} to {weekly_df['date'].max()}")
print(f"  Regions with data: {weekly_df['Refinery_Region'].nunique()}")

# ============================================================================
# Step 5: Save Results
# ============================================================================
print("\n5. Saving results...")

OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
weekly_df.to_parquet(OUTPUT_PATH, index=False)
print(f"  Saved to: {OUTPUT_PATH}")

# Also save as CSV for inspection
csv_output = ARTIFACTS_DIR / "refinery_regions_weekly.csv"
weekly_df.to_csv(csv_output, index=False)
print(f"  Also saved as CSV: {csv_output}")

# Summary by region
print("\n6. Summary by Refinery_Region:")
for region in sorted(weekly_df['Refinery_Region'].unique()):
    region_data = weekly_df[weekly_df['Refinery_Region'] == region]
    metrics = sorted(region_data['metric'].unique())
    print(f"  {region}: {len(region_data)} rows, metrics: {', '.join(metrics)}")

print("\n" + "=" * 80)
print("COMPLETE")
print("=" * 80)
print(f"\nSummary:")
print(f"  - Processed {len(FILE_METRICS)} metric files")
print(f"  - Extracted data for {weekly_df['Refinery_Region'].nunique()} Refinery_Regions")
print(f"  - Total weekly observations: {len(weekly_df)}")
print(f"\nNext steps:")
print(f"  1. Review {OUTPUT_PATH}")
print(f"  2. Update src/01_loading_checks.py to use this data")
print(f"  3. Update analysis scripts to work with Refinery_Region level data")
