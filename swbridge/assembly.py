"""Validated input for inserting external components into an assembly."""
from pydantic import BaseModel, ConfigDict, Field

class ComponentPlacement(BaseModel):
    """Component file and absolute assembly-origin position in mm, identity rotation."""
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    path: str = Field(min_length=1)
    x_mm: float = Field(default=0, ge=-1e6, le=1e6)
    y_mm: float = Field(default=0, ge=-1e6, le=1e6)
    z_mm: float = Field(default=0, ge=-1e6, le=1e6)

from typing import Literal

class MateReference(BaseModel):
    """Exact instance and named plane/axis or persistent face ID from list_mate_references."""
    model_config = ConfigDict(extra="forbid")
    component_name: str = Field(min_length=1,max_length=512)
    kind: Literal["plane","axis","face"]
    reference: str = Field(min_length=1,max_length=11000)
