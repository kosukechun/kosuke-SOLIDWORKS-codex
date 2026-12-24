from math import hypot, pi, isfinite, cos, sin, tau
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from . import native_kernel

class Hole(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    x_mm: float
    y_mm: float
    diameter_mm: float = Field(gt=0, le=100000)

class Profile(BaseModel):
    """All dimensions in mm; profile centered at the origin; holes are through holes."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    shape: Literal["rectangle", "circle"]
    depth_mm: float = Field(gt=0, le=100000)
    width_mm: float | None = Field(default=None, gt=0, le=100000)
    height_mm: float | None = Field(default=None, gt=0, le=100000)
    diameter_mm: float | None = Field(default=None, gt=0, le=100000)
    holes: list[Hole] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def check_geometry(self):
        if self.shape == "rectangle":
            if self.width_mm is None or self.height_mm is None or self.diameter_mm is not None:
                raise ValueError("rectangle needs width_mm and height_mm only")
        elif self.diameter_mm is None or self.width_mm is not None or self.height_mm is not None:
            raise ValueError("circle needs diameter_mm only")
        if native_kernel.check_and_volume(self) is not None:
            return self
        for i, h in enumerate(self.holes):
            r = h.diameter_mm / 2
            if self.shape == "rectangle":
                inside = abs(h.x_mm) + r < self.width_mm/2 and abs(h.y_mm) + r < self.height_mm/2
            else:
                inside = hypot(h.x_mm, h.y_mm) + r < self.diameter_mm/2
            if not inside:
                raise ValueError(f"hole {i+1} touches/exceeds outer profile")
            for old in self.holes[:i]:
                if hypot(h.x_mm-old.x_mm, h.y_mm-old.y_mm) <= r + old.diameter_mm/2:
                    raise ValueError("holes overlap or touch")
        return self

    def volume_mm3(self):
        result=native_kernel.check_and_volume(self)
        if result is not None:
            return result[0]
        outer = self.width_mm * self.height_mm if self.shape == "rectangle" else pi*(self.diameter_mm/2)**2
        return (outer-sum(pi*(h.diameter_mm/2)**2 for h in self.holes))*self.depth_mm

def flange_profile(outer_mm: float, bore_mm: float, depth_mm: float,
                   bolt_circle_mm: float, bolt_diameter_mm: float, bolt_count: int) -> Profile:
    if not 1 <= bolt_count <= 200 or any(not isfinite(v) or v <= 0 for v in
                  (outer_mm, bore_mm, depth_mm, bolt_circle_mm, bolt_diameter_mm)):
        raise ValueError("positive finite dimensions and 1..200 bolts required")
    holes = [Hole(x_mm=0,y_mm=0,diameter_mm=bore_mm)]
    holes += [Hole(x_mm=x, y_mm=y, diameter_mm=bolt_diameter_mm) for x,y in native_kernel.bolt_centers(bolt_circle_mm,bolt_count)]
    return Profile(shape="circle", diameter_mm=outer_mm, depth_mm=depth_mm, holes=holes)
