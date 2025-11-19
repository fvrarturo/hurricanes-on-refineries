import pandas as pd
from datetime import timedelta

def to_week_fri(dt_series):
    """Convert datetime series to Friday week-ending dates."""
    return (pd.to_datetime(dt_series).dt.to_period("W-FRI").dt.to_timestamp(how="end"))

def build_event_window(event_weeks, k=8):
    """Build a cartesian product of events × relative weeks."""
    idx = pd.MultiIndex.from_product([event_weeks.index, range(-k, k+1)],
                                     names=["event_id","rel_week"])
    frame = idx.to_frame().reset_index(drop=True)
    frame["week"] = event_weeks.loc[frame["event_id"]].values + pd.to_timedelta(frame["rel_week"]*7, unit="D")
    return frame

def winsorize(series, p=(0.01, 0.99)):
    """Winsorize series at given percentiles."""
    ql, qh = series.quantile([p[0], p[1]])
    return series.clip(lower=ql, upper=qh)

def load_refinery_locations(artifacts_dir):
    """
    Load refinery locations, preferring Refinery_Region level weighted locations if available.
    Returns DataFrame with standardized columns and a flag indicating what type of locations were used.
    
    Parameters:
    -----------
    artifacts_dir : Path
        Path to artifacts directory
        
    Returns:
    --------
    refinery_locs : pd.DataFrame
        DataFrame with refinery location data
    using_weighted : bool
        True if weighted locations were loaded, False if region-based locations were used
    """
    import pandas as pd
    
    # Prefer Refinery_Region level locations (most granular)
    region_locs_path = artifacts_dir / "refinery_region_locations_weighted.csv"
    weighted_locs_path = artifacts_dir / "refinery_locations_weighted.csv"
    best_locs_path = artifacts_dir / "refinery_locations_best.csv"
    
    if region_locs_path.exists():
        refinery_locs = pd.read_csv(region_locs_path)
        # Rename columns to match expected format
        refinery_locs = refinery_locs.rename(columns={
            'Refinery_Region': 'facility_name',
            'lat_center': 'lat_center',
            'lon_center': 'lon_center',
            'lat_min': 'lat_min',
            'lat_max': 'lat_max',
            'lon_min': 'lon_min',
            'lon_max': 'lon_max',
            'in_gulf_state': 'in_gulf_state'
        })
        # Create region_code from Refinery_Region name
        refinery_locs['region_code'] = refinery_locs['facility_name']
        refinery_locs['region_type'] = 'refinery_region'
        using_weighted = True
    elif weighted_locs_path.exists():
        refinery_locs = pd.read_csv(weighted_locs_path)
        # Rename columns to match expected format
        refinery_locs = refinery_locs.rename(columns={
            'PADD_N': 'padd',
            'lat_center': 'lat_center',
            'lon_center': 'lon_center',
            'lat_min': 'lat_min',
            'lat_max': 'lat_max',
            'lon_min': 'lon_min',
            'lon_max': 'lon_max',
            'in_gulf_state': 'in_gulf_state'
        })
        # Create facility_name from PADD number
        refinery_locs['facility_name'] = 'PADD ' + refinery_locs['padd'].astype(str)
        refinery_locs['region_code'] = 'PADD' + refinery_locs['padd'].astype(str)
        refinery_locs['region_type'] = 'padd'
        using_weighted = True
    else:
        refinery_locs = pd.read_csv(best_locs_path)
        refinery_locs = refinery_locs.copy()
        refinery_locs["region_code"] = refinery_locs["facility_name"]
        using_weighted = False
    
    return refinery_locs, using_weighted

def get_gulf_regions(refinery_locs, using_weighted):
    """
    Get Gulf Coast regions from refinery locations DataFrame.
    
    Parameters:
    -----------
    refinery_locs : pd.DataFrame
        Refinery locations DataFrame
    using_weighted : bool
        True if using weighted locations, False if using region-based locations
        
    Returns:
    --------
    gulf_regions : pd.DataFrame
        Filtered DataFrame containing only Gulf Coast regions
    """
    refinery_locs = refinery_locs.copy()
    
    if "region_type" in refinery_locs.columns and refinery_locs["region_type"].iloc[0] == "refinery_region":
        # Using Refinery_Region level locations - filter to Gulf Coast regions
        # Check for PADD_N column or filter by region name
        if "PADD_N" in refinery_locs.columns:
            gulf_regions = refinery_locs[refinery_locs["PADD_N"] == 3].copy()
        else:
            # Filter by region name containing Gulf Coast indicators
            gulf_keywords = ["Gulf Coast", "Texas", "Louisiana", "New Mexico", "North Louisiana-Arkansas"]
            gulf_mask = refinery_locs["facility_name"].str.contains(
                "|".join(gulf_keywords), case=False, na=False
            )
            gulf_regions = refinery_locs[gulf_mask].copy()
    elif "padd" in refinery_locs.columns:
        # Using weighted PADD locations - filter to PADD 3 (Gulf Coast)
        gulf_regions = refinery_locs[refinery_locs["padd"] == 3].copy()
    else:
        # Using region-based locations (original method)
        # Handle multiple Gulf Coast regions
        gulf_coast_count = (refinery_locs["facility_name"] == "Gulf Coast").sum()
        if gulf_coast_count > 1:
            gulf_mask = refinery_locs["facility_name"] == "Gulf Coast"
            gulf_indices = refinery_locs[gulf_mask].reset_index(drop=True).index
            refinery_locs.loc[gulf_mask, "region_code"] = [
                f"Gulf Coast_{i}" for i in gulf_indices
            ]
        gulf_regions = refinery_locs[
            refinery_locs["facility_name"].str.contains("Gulf", case=False, na=False)
        ].copy()
    
    return gulf_regions

