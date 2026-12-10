POST /api/simulate/

1.{
  "geometry": {
    "type": "Polygon",
    "coordinates": [
      [
        [72.828, 18.934],
        [72.830, 18.934],
        [72.830, 18.936],
        [72.828, 18.936],
        [72.828, 18.934]
      ]
    ]
  },
  "intervention_type": "tree_plantation",
  "ndvi_delta": 0.05
}

2.{
  "geometry": {
    "type": "Polygon",
    "coordinates": [
      [
        [72.828, 18.934],
        [72.830, 18.934],
        [72.830, 18.936],
        [72.828, 18.936],
        [72.828, 18.934]
      ]
    ]
  },
  "intervention_type": "cool_roofing",
  "ndvi_delta": 0.02
}


3.{
  "geometry": {
    "type": "Polygon",
    "coordinates": [
      [
        [72.828, 18.934],
        [72.830, 18.934],
        [72.830, 18.936],
        [72.828, 18.936],
        [72.828, 18.934]
      ]
    ]
  },
  "intervention_type": "urban_wetland",
  "ndvi_delta": 0.08
}


4.. broken payload to check legitemacy
{
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[72.828, 18.934], [72.8281, 18.9341], [72.828, 18.934]]]
  },
  "intervention_type": "tree_plantation",
  "ndvi_delta": 0.05
}


POST /api/optimize/

{"budget": 0}
{"budget": 1000}
{"budget": 50000000}
{"budget": 5000000000}
{"budget": 50000000}
{"budget": 1000000000}