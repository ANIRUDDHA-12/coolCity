def clamp_ndvi_delta(actual_ndvi_delta: float, catalog_max: float, p95_delta_ndvi: float) -> tuple[float, bool, str | None]:
    """
    Clamps the requested NDVI delta to the minimum of the intervention's theoretical max 
    and the 95th percentile of the training data.
    """
    ceiling = min(catalog_max, p95_delta_ndvi)
    clamped = False
    message = None
    
    if actual_ndvi_delta > ceiling:
        actual_ndvi_delta = ceiling
        clamped = True
        message = (f"Requested ndvi_delta exceeded supported magnitude. Clamped to {ceiling:.4f} "
                   "as the model's training data doesn't support predictions beyond this magnitude.")
                   
    return actual_ndvi_delta, clamped, message
