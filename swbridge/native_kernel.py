"""Cython extension dispatch, with explicit pure Python fallback."""
import os
from math import pi,cos,sin,tau
try:
    from . import _native
except ImportError:
    _native=None

def engine():
    mode=os.getenv("SWBRIDGE_NATIVE_MODE","auto")
    if mode not in ("auto","required","python"):
        raise ValueError("SWBRIDGE_NATIVE_MODE must be auto, required or python")
    if mode=="required" and _native is None:
        raise RuntimeError("Cython native extension missing. Run scripts/build-hybrid.ps1 or provide the matching binary.")
    return "cython-cpp" if _native is not None and mode!="python" else "python"

def check_and_volume(profile):
    """Return (volume, engine) or None if C++ is not selected. Data already typed by Pydantic."""
    if engine()!="cython-cpp":
        return None
    s=0 if profile.shape=="rectangle" else 1
    holes=[(h.x_mm,h.y_mm,h.diameter_mm) for h in profile.holes]
    return _native.profile_volume(s,profile.width_mm or 0.,profile.height_mm or 0.,
                                  profile.diameter_mm or 0.,profile.depth_mm,holes),"cython-cpp"

def bolt_centers(pcd,count):
    if engine()=="cython-cpp":
        return _native.bolt_centers(pcd,count)
    return [(pcd/2*cos(tau*i/count),pcd/2*sin(tau*i/count)) for i in range(count)]
