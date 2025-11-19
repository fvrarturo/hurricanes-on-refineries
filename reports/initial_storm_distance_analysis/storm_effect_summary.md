# Storm Effect Summary

Generated: 2025-11-12 18:36:45

## Overall Statistics

| Metric | Mean | Median | 10th pct | 90th pct |
|--------|------|--------|----------|----------|
| Distance to landfall (km) | 1074.8 | 1078.4 | 341.6 | 1889.7 |
| Utilization drop (pp) | -3.12 | -1.88 | -11.00 | 3.28 |
| Recovery (pp @+4w) | 1.31 | 0.00 | -2.49 | 7.10 |

## Regional Statistics

| Region | Avg Util Drop (pp) | Avg Recovery (pp) | # Events |
|--------|-------------------|-------------------|----------|
| Gulf Coast (PADD 3) | -3.26 | 0.34 | 137 |
| Louisiana Gulf Coast Refinery District | -4.84 | 0.30 | 137 |
| Refining District New Mexico | -2.07 | 2.27 | 137 |
| Refining District North Louisiana-Arkansas | -4.10 | 2.21 | 137 |
| Refining District Texas Gulf Coast | -3.51 | 1.09 | 137 |
| Texas Inland Refinery District | -0.94 | 1.64 | 137 |


## Regression Results

R²: 0.048

### Coefficients:
- **max_wind_kt**: -0.0233
- **distance_km**: 0.0019
- **region_Gulf Coast (PADD 3)**: -0.0027
- **region_Louisiana Gulf Coast Refinery District**: -1.5035
- **region_Refining District New Mexico**: -0.4624
- **region_Refining District North Louisiana-Arkansas**: -1.2086
- **region_Refining District Texas Gulf Coast**: -0.4327
- **region_Texas Inland Refinery District**: 0.5330
