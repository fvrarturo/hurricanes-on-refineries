# Weather-Utilization Correlations

## Note
Weather correlation analysis requires weather variables (wind_speed, precipitation) to be merged with the panel data.
This will be implemented when weather data is available.

## Current Analysis
- Using `max_wind_kt` from hurricane events (storm intensity at landfall)
- Correlation between storm intensity and utilization drop: See event impacts summary

## Available Data
- Hurricane track data with coordinates: `artifacts/hurricane_tracks.csv` (if extracted)
- Full IBTrACS file: `data/Hurricanes/IBTracs_since1980.nc` (contains usa_lat, usa_lon, usa_wind for all storms)

---
*Generated: 2025-11-12 13:37:49*
