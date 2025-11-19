# Initial Exploration Summary

## Timeframe Analyzed
- **Period:** 2000-2025
- **Refinery data coverage:** 2000-01-07 to 2025-08-15
- **Price data coverage:** 2000-01-04 to 2025-10-27
- **Number of Gulf Coast hurricane events:** 200 events

## Key Statistics

### Refinery Utilization (Gulf Coast Refinery_Regions)
- **Number of regions:** 6
- **Median utilization (across all regions):** 92.1%
- **Mean utilization (across all regions):** 90.7%
- **Std deviation:** 8.6%
- **Min/Max:** 19.9% / 112.6%

### Utilization by Region
- **Gulf Coast (PADD 3):** Mean = 90.2%, Median = 91.3%, N = 1337
- **Louisiana Gulf Coast Refinery District:** Mean = 91.6%, Median = 93.3%, N = 1337
- **Refining District New Mexico:** Mean = 85.7%, Median = 86.9%, N = 1337
- **Refining District North Louisiana-Arkansas:** Mean = 95.4%, Median = 96.3%, N = 1337
- **Refining District Texas Gulf Coast:** Mean = 89.5%, Median = 90.7%, N = 1337
- **Texas Inland Refinery District:** Mean = 91.8%, Median = 92.9%, N = 1337


### Price Statistics
- **Conv. Gasoline - New York Harbor:** Mean = 1.878, Median = 1.901, N = 1348
- **Conv. Gasoline - Regular:** Mean = 1.831, Median = 1.867, N = 1348
- **Crude Oil - Brent - Europe:** Mean = 63.782, Median = 63.068, N = 1348
- **Crude Oil - WTI - Cushing Oklahoma:** Mean = 66.817, Median = 66.106, N = 1348
- **Heating Oil - New York Harbor:** Mean = 1.927, Median = 1.890, N = 1348

### Correlations
- **Top utilization-price correlations (absolute):**
  - Propane - Mont Belvieu Texas: -0.127
  - Conv. Gasoline - New York Harbor: 0.110
  - LS Diesel - Los Angeles: 0.095
  - Conv. Gasoline - Regular: 0.091
  - LS Diesel - New York Harbor: 0.090

## Notes
- All correlations are descriptive and non-causal.
- Event effects are calculated as changes from week -1 to week +1 relative to landfall.
- Utilization data is at Refinery_Region level (granular sub-regions within Gulf Coast).
- Analysis performed region-by-region to capture spatial heterogeneity.
- Price data is daily, aggregated to weekly for analysis.

---
*Generated: 2025-11-12 14:59:28*
