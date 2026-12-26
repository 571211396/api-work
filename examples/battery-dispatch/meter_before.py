"""Legacy metering adapter. The dispatch engine must use both functions."""
def grid_wh(load_wh, step):
    if step >= 0:
        return load_wh + step * 1000
    return load_wh + step * 950

def peak_kw(wh):
    return wh / 1000
