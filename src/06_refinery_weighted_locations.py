#!/usr/bin/env python3
"""
Process main_refineries.csv to calculate production-weighted locations per Refinery_Region.
This improves geolocation accuracy by weighting refinery locations by their production capacity
at the granular Refinery_Region level (matching all_refineries_combined.csv column names).
"""
import pandas as pd
import numpy as np
from pathlib import Path
import warnings
warnings.filterwarnings('ignore')

# Try to import geocoding libraries
try:
    from geopy.geocoders import Nominatim
    from geopy.exc import GeocoderTimedOut, GeocoderServiceError
    HAS_GEOPY = True
except ImportError:
    HAS_GEOPY = False
    print("Warning: geopy not available. Will use approximate coordinates.")

# Paths
ARTIFACTS_DIR = Path(__file__).parent.parent / "artifacts"
DATA_DIR = Path(__file__).parent.parent / "data"
MAIN_REFINERIES_PATH = ARTIFACTS_DIR / "main_refineries.csv"
OUTPUT_PATH = ARTIFACTS_DIR / "refinery_locations_weighted.csv"
OUTPUT_REGION_PATH = ARTIFACTS_DIR / "refinery_region_locations_weighted.csv"

print("=" * 80)
print("PRODUCTION-WEIGHTED REFINERY LOCATIONS")
print("=" * 80)

# ============================================================================
# Helper Functions
# ============================================================================

# Comprehensive location database
LOCATION_COORDS = {
    # PADD 1 (East Coast)
    'tulsa': (36.1540, -95.9928),
    'linden': (40.6220, -74.2446),
    'paulsboro': (39.8304, -75.2405),
    'delaware city': (39.5779, -75.5888),
    'trainer': (39.8279, -75.4144),
    'savannah': (32.0809, -81.0912),
    'warren': (41.8440, -79.1450),
    'saint john': (45.2733, -66.0633),  # New Brunswick, Canada
    'convent': (30.0208, -90.8298),  # Louisiana
    'norco': (29.9983, -90.4123),  # Louisiana
    'chalmett': (29.9427, -89.9634),  # Louisiana (Chalmette)
    'chalmette': (29.9427, -89.9634),  # Louisiana
    'meraux': (29.9294, -89.9217),  # Louisiana
    'port allen': (30.4541, -91.2101),  # Louisiana
    'krotz springs': (30.5369, -91.7582),  # Louisiana
    'garyville': (30.0566, -90.4990),  # Louisiana
    'baton rouge': (30.4515, -91.1871),  # Louisiana
    'lake charles': (30.2266, -93.2174),  # Louisiana
    'shreveport': (32.5252, -93.7502),  # Louisiana
    'galena park': (29.7330, -95.2302),  # Texas
    'channelview': (29.7986, -95.1147),  # Texas
    'three rivers': (28.4603, -98.1825),  # Texas
    'sunray': (36.0170, -101.8246),  # Texas
    'tyler': (32.3513, -95.3011),  # Texas
    'sweeny': (29.0386, -95.6986),  # Texas
    'sandersville': (31.7860, -89.0342),  # Mississippi
    'atmore': (31.0232, -87.4939),  # Alabama
    'saraland': (30.8207, -88.0700),  # Alabama
    'tuscaloosa': (33.2098, -87.5692),  # Alabama
    'el dorado': (33.2115, -92.6663),  # Arkansas
    'smackover': (33.3640, -92.7257),  # Arkansas
    'artesia': (32.8423, -104.4033),  # New Mexico
    
    # PADD 2 (Midwest)
    'mcpherson': (38.3708, -97.6642),
    'rosemount': (44.7394, -93.1258),
    'superior': (46.7208, -92.1041),
    'robinson': (39.0053, -87.7392),
    'detroit': (42.3314, -83.0458),
    'whiting': (41.6798, -87.4948),
    'roxana': (38.8489, -90.0762),
    'lima': (40.7426, -84.1052),
    'mount vernon': (37.9332, -87.8950),
    'cheyenne': (41.1400, -104.8197),
    'st. paul': (44.9537, -93.0900),
    
    # PADD 3 (Gulf Coast) - already have many
    'vicksburg': (32.3526, -90.8779),
    
    # PADD 4 (Rocky Mountains)
    'wood cross': (40.8716, -111.9383),
    'casper': (42.8666, -106.3131),
    'billings': (45.7833, -108.5007),
    'evans': (40.3764, -104.6925),
    'woods cross': (40.8716, -111.9383),
    'commerce city': (39.8083, -104.9339),
    'salt lake city': (40.7608, -111.8910),
    'newcastle': (43.8544, -104.2046),
    
    # PADD 5 (West Coast)
    'richmond': (37.9358, -122.3478),
    'el segundo': (33.9192, -118.4165),
    'kapolei': (21.3356, -158.0802),
    'wilmington': (33.7701, -118.1937),  # CA
    'ferndale': (48.8465, -122.7024),
    'los angeles': (34.0522, -118.2437),
    'martinez': (38.0194, -122.1341),
    'benicia': (38.0494, -122.1586),
    'torrance': (33.8358, -118.3406),
    'anacortes': (48.5126, -122.6782),
    'blaine': (48.9937, -122.7471),
}

def geocode_location(location, state_hint=None):
    """
    Geocode a location string to lat/lon coordinates.
    Falls back to approximate coordinates if geocoding fails.
    """
    location_lower = location.lower().strip()
    
    # Check database first
    if location_lower in LOCATION_COORDS:
        return LOCATION_COORDS[location_lower]
    
    if HAS_GEOPY:
        try:
            geolocator = Nominatim(user_agent="hurricane_refinery_analysis", timeout=10)
            query = f"{location}, USA"
            if state_hint:
                query = f"{location}, {state_hint}, USA"
            
            location_obj = geolocator.geocode(query)
            if location_obj:
                return location_obj.latitude, location_obj.longitude
        except (GeocoderTimedOut, GeocoderServiceError, Exception) as e:
            pass
    
    # Fallback: approximate coordinates for common locations
    if "houston" in location_lower or "deer park" in location_lower or "pasadena" in location_lower:
        return 29.7604, -95.3698
    elif "port arthur" in location_lower:
        return 29.8850, -93.9399
    elif "corpus christi" in location_lower:
        return 27.8006, -97.3964
    elif "baytown" in location_lower or "beaumont" in location_lower:
        return 29.7604, -94.9774
    elif "galveston" in location_lower or "texas city" in location_lower:
        return 29.3013, -94.7977
    elif "lake charles" in location_lower:
        return 30.2266, -93.2174
    elif "baton rouge" in location_lower:
        return 30.4515, -91.1871
    elif "pascagoula" in location_lower:
        return 30.3658, -88.5561
    elif "new orleans" in location_lower or "chalmett" in location_lower or "meraux" in location_lower:
        return 29.9511, -90.0715
    elif "garyville" in location_lower:
        return 30.0566, -90.4990
    elif "krotz springs" in location_lower:
        return 30.5369, -91.7582
    elif "port allen" in location_lower:
        return 30.4541, -91.2101
    elif "tuscaloosa" in location_lower or "saraland" in location_lower:
        return 33.2098, -87.5692
    elif "atmore" in location_lower:
        return 31.0232, -87.4939
    elif "el dorado" in location_lower:
        return 33.2115, -92.6663
    elif "smackover" in location_lower:
        return 33.3640, -92.7257
    elif "big spring" in location_lower:
        return 32.2504, -101.4787
    elif "artesia" in location_lower:
        return 32.8423, -104.4033
    elif "el paso" in location_lower:
        return 31.7619, -106.4850
    elif "borger" in location_lower:
        return 35.6678, -101.3974
    elif "sweeny" in location_lower:
        return 29.0386, -95.6986
    
    # Default: return None if we can't geocode
    return None, None

def weighted_mean(values, weights):
    """Calculate weighted mean."""
    if len(values) == 0 or len(weights) == 0:
        return None
    values = np.array(values)
    weights = np.array(weights)
    return np.average(values, weights=weights)

def weighted_std(values, weights):
    """Calculate weighted standard deviation."""
    if len(values) == 0 or len(weights) == 0:
        return None
    values = np.array(values)
    weights = np.array(weights)
    mean = weighted_mean(values, weights)
    variance = np.average((values - mean)**2, weights=weights)
    return np.sqrt(variance)

# ============================================================================
# Step 1: Load and Process Main Refineries
# ============================================================================
print("\n1. Loading main refineries data...")
if not MAIN_REFINERIES_PATH.exists():
    print(f"  Error: {MAIN_REFINERIES_PATH} not found!")
    exit(1)

df = pd.read_csv(MAIN_REFINERIES_PATH)
print(f"  Loaded {len(df)} refineries")
print(f"  PADDs: {sorted(df['PADD_N'].unique())}")
print(f"  Refinery Regions: {df['Refinery_Region'].nunique()} unique regions")
print(f"  Sample regions: {sorted(df['Refinery_Region'].unique())[:5]}")

# ============================================================================
# Step 2: Geocode Locations
# ============================================================================
print("\n2. Geocoding refinery locations...")
df['lat'] = None
df['lon'] = None

# Extract state hints from Location (if available)
df['state_hint'] = None
for idx, row in df.iterrows():
    location = str(row['Location'])
    # Try to extract state abbreviation
    state_abbrevs = ['AL', 'AK', 'AZ', 'AR', 'CA', 'CO', 'CT', 'DE', 'FL', 'GA',
                     'HI', 'ID', 'IL', 'IN', 'IA', 'KS', 'KY', 'LA', 'ME', 'MD',
                     'MA', 'MI', 'MN', 'MS', 'MO', 'MT', 'NE', 'NV', 'NH', 'NJ',
                     'NM', 'NY', 'NC', 'ND', 'OH', 'OK', 'OR', 'PA', 'RI', 'SC',
                     'SD', 'TN', 'TX', 'UT', 'VT', 'VA', 'WA', 'WV', 'WI', 'WY']
    
    for state in state_abbrevs:
        if state in location.upper():
            df.at[idx, 'state_hint'] = state
            break

# Geocode each location
geocoded_count = 0
for idx, row in df.iterrows():
    location = str(row['Location'])
    state_hint = row['state_hint']
    
    lat, lon = geocode_location(location, state_hint)
    if lat is not None and lon is not None:
        df.at[idx, 'lat'] = lat
        df.at[idx, 'lon'] = lon
        geocoded_count += 1
    else:
        print(f"  Warning: Could not geocode {location}")

print(f"  Geocoded {geocoded_count}/{len(df)} locations")

# ============================================================================
# Step 3: Calculate Production Percentages per Refinery_Region
# ============================================================================
print("\n3. Calculating production percentages per Refinery_Region...")

# Calculate total production per Refinery_Region
region_totals = df.groupby('Refinery_Region')['Tot_Prod'].sum()

# Calculate percentage within each Refinery_Region
df['Tot_Prod_Pct_Region'] = df.apply(
    lambda row: (row['Tot_Prod'] / region_totals[row['Refinery_Region']]) * 100
    if region_totals[row['Refinery_Region']] > 0 else 0,
    axis=1
)

# Also keep PADD-level percentages for backward compatibility
padd_totals = df.groupby('PADD_N')['Tot_Prod'].sum()
df['Tot_Prod_Pct_Padd'] = df.apply(
    lambda row: (row['Tot_Prod'] / padd_totals[row['PADD_N']]) * 100
    if padd_totals[row['PADD_N']] > 0 else 0,
    axis=1
)

print("  Production percentages calculated:")
for region in sorted(df['Refinery_Region'].unique()):
    region_df = df[df['Refinery_Region'] == region]
    print(f"    {region}: {len(region_df)} refineries, "
          f"total production: {region_totals[region]:,.0f} bbl/day")

# ============================================================================
# Step 4: Calculate Weighted Mean and Std Lat/Lon per Refinery_Region
# ============================================================================
print("\n4. Calculating weighted mean and std lat/lon per Refinery_Region...")

region_stats = []
for region in sorted(df['Refinery_Region'].unique()):
    region_df = df[df['Refinery_Region'] == region].copy()
    
    # Filter to refineries with valid coordinates
    valid_coords = region_df[region_df['lat'].notna() & region_df['lon'].notna()].copy()
    
    if len(valid_coords) == 0:
        print(f"  Warning: {region} has no valid coordinates")
        continue
    
    # Calculate weighted statistics using production percentage within region
    weights = valid_coords['Tot_Prod_Pct_Region'].values / 100  # Convert to fraction
    
    lat_mean = weighted_mean(valid_coords['lat'].values, weights)
    lon_mean = weighted_mean(valid_coords['lon'].values, weights)
    lat_std = weighted_std(valid_coords['lat'].values, weights)
    lon_std = weighted_std(valid_coords['lon'].values, weights)
    
    # Also calculate min/max for bounding box
    lat_min = valid_coords['lat'].min()
    lat_max = valid_coords['lat'].max()
    lon_min = valid_coords['lon'].min()
    lon_max = valid_coords['lon'].max()
    
    # Get PADD number (should be same for all refineries in a region)
    padd_num = valid_coords['PADD_N'].iloc[0] if len(valid_coords) > 0 else None
    in_gulf_state = (padd_num == 3)
    
    region_stats.append({
        'Refinery_Region': region,
        'PADD_N': padd_num,
        'lat_center': lat_mean,
        'lon_center': lon_mean,
        'lat_std': lat_std,
        'lon_std': lon_std,
        'lat_min': lat_min,
        'lat_max': lat_max,
        'lon_min': lon_min,
        'lon_max': lon_max,
        'num_refineries': len(valid_coords),
        'total_production': region_totals[region],
        'in_gulf_state': in_gulf_state
    })
    
    print(f"  {region}: "
          f"center=({lat_mean:.4f}, {lon_mean:.4f}), "
          f"std=({lat_std:.4f}, {lon_std:.4f}), "
          f"n={len(valid_coords)}")

# Create output DataFrame for Refinery_Region level
region_output_df = pd.DataFrame(region_stats)

# Also calculate PADD-level stats for backward compatibility
print("\n4b. Calculating weighted mean and std lat/lon per PADD (for backward compatibility)...")

padd_stats = []
for padd in sorted(df['PADD_N'].unique()):
    padd_df = df[df['PADD_N'] == padd].copy()
    
    # Filter to refineries with valid coordinates
    valid_coords = padd_df[padd_df['lat'].notna() & padd_df['lon'].notna()].copy()
    
    if len(valid_coords) == 0:
        print(f"  Warning: PADD {padd} has no valid coordinates")
        continue
    
    # Calculate weighted statistics
    weights = valid_coords['Tot_Prod_Pct_Padd'].values / 100  # Convert to fraction
    
    lat_mean = weighted_mean(valid_coords['lat'].values, weights)
    lon_mean = weighted_mean(valid_coords['lon'].values, weights)
    lat_std = weighted_std(valid_coords['lat'].values, weights)
    lon_std = weighted_std(valid_coords['lon'].values, weights)
    
    # Also calculate min/max for bounding box
    lat_min = valid_coords['lat'].min()
    lat_max = valid_coords['lat'].max()
    lon_min = valid_coords['lon'].min()
    lon_max = valid_coords['lon'].max()
    
    # Determine if in Gulf state (PADD 3)
    in_gulf_state = (padd == 3)
    
    padd_stats.append({
        'PADD_N': padd,
        'lat_center': lat_mean,
        'lon_center': lon_mean,
        'lat_std': lat_std,
        'lon_std': lon_std,
        'lat_min': lat_min,
        'lat_max': lat_max,
        'lon_min': lon_min,
        'lon_max': lon_max,
        'num_refineries': len(valid_coords),
        'total_production': padd_totals[padd],
        'in_gulf_state': in_gulf_state
    })
    
    print(f"  PADD {padd}: "
          f"center=({lat_mean:.4f}, {lon_mean:.4f}), "
          f"std=({lat_std:.4f}, {lon_std:.4f}), "
          f"n={len(valid_coords)}")

# Create output DataFrame for PADD level (backward compatibility)
output_df = pd.DataFrame(padd_stats)

# ============================================================================
# Step 5: Save Results
# ============================================================================
print("\n5. Saving results...")

# Save weighted Refinery_Region locations (primary output)
OUTPUT_REGION_PATH.parent.mkdir(parents=True, exist_ok=True)
region_output_df.to_csv(OUTPUT_REGION_PATH, index=False)
print(f"  Saved weighted Refinery_Region locations to: {OUTPUT_REGION_PATH}")

# Also save weighted PADD locations (for backward compatibility)
OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
output_df.to_csv(OUTPUT_PATH, index=False)
print(f"  Saved weighted PADD locations to: {OUTPUT_PATH}")

# Also save the enhanced main refineries file with geocoded coordinates
enhanced_refineries_path = ARTIFACTS_DIR / "main_refineries_geocoded.csv"
df.to_csv(enhanced_refineries_path, index=False)
print(f"  Saved geocoded refineries to: {enhanced_refineries_path}")

print("\n" + "=" * 80)
print("COMPLETE")
print("=" * 80)
print(f"\nSummary:")
print(f"  - Processed {len(df)} refineries")
print(f"  - Geocoded {geocoded_count} locations")
print(f"  - Calculated weighted locations for {len(region_output_df)} Refinery_Regions")
print(f"  - Calculated weighted locations for {len(output_df)} PADDs (backward compatibility)")
print(f"\nOutput files:")
print(f"  - {OUTPUT_REGION_PATH} (Refinery_Region level - PRIMARY)")
print(f"  - {OUTPUT_PATH} (PADD level - backward compatibility)")
print(f"  - {enhanced_refineries_path} (individual refinery coordinates)")
print(f"\nNext steps:")
print(f"  1. Review {OUTPUT_REGION_PATH}")
print(f"  2. Update data processing to use Refinery_Region level data")
print(f"  3. Update src/05_storm_distance.py to use Refinery_Region locations")
print(f"  4. Re-run distance analysis with improved granularity")

