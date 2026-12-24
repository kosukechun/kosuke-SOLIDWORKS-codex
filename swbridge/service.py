"""One typed operation layer for MCP, CLI and Python SDK usage."""
from pathlib import Path
from math import isfinite, radians
from threading import RLock
from functools import wraps
import csv
from typing import Literal
from pydantic import validate_call, ConfigDict
from .config import Settings, BridgeError
from .backend import CADBackend, MockBackend
from .solidworks import SolidWorksBackend
from .csharp_backend import CSharpBackend
from . import native_kernel
from .geometry import Profile, flange_profile
from .analysis import grid, make_case

CAD_EXT=(".sldprt",".sldasm",".slddrw")
TOOLS=("status","active_document","open_document","list_features","list_dimensions","get_dimension",
       "list_configurations","switch_configuration","list_components","mass_properties","preview_profile","create_profile",
       "create_flange","set_dimension","rebuild","save_part","export_model","sweep_dimension",
       "plan_grid","prepare_analysis_case")

def operation(fn):
    """Serializes operations and validates CLI/Python inputs as well as MCP inputs."""
    checked=validate_call(fn,config=ConfigDict(arbitrary_types_allowed=True,allow_inf_nan=False))
    @wraps(fn)
    def wrapped(self,*args,**kwargs):
        with self._lock:
            if self.settings.backend == "solidworks" and self.settings.cad_engine == "python":
                # Keep COM initialized until all backend locals have gone out of scope.
                import sys
                if sys.platform=="win32":
                    import pythoncom
                    pythoncom.CoInitialize()
                    try:
                        return checked(self,*args,**kwargs)
                    finally:
                        pythoncom.CoUninitialize()
            return checked(self,*args,**kwargs)
    return wrapped

class Service:
    def __init__(self,settings:Settings,backend:CADBackend|None=None):
        self.settings=settings
        self.cad=backend or (MockBackend(settings.workspace.resolve()) if settings.backend=="mock"
                             else CSharpBackend(settings) if settings.cad_engine=="csharp"
                             else SolidWorksBackend(settings))
        self._lock=RLock()
    def close(self):
        close=getattr(self.cad,"close",None)
        if close:
            close()
    def _model(self,path,part=False):
        return self.settings.path(path,suffixes=(".sldprt",) if part else CAD_EXT,
                                  exists=self.settings.backend!="mock")
    def _limit(self,limit):
        if not 1<=limit<=1000:
            raise BridgeError("limit must be 1..1000")
        return limit
    def _si(self,value,unit):
        if not isfinite(value):
            raise BridgeError("finite value required")
        return value/1000 if unit=="mm" else radians(value) if unit=="deg" else value

    @operation
    def status(self)->dict:
        """Test connection and report the backend, workspace and write policy; no CAD file content."""
        return {**self.cad.status(),"workspace":str(self.settings.workspace),"allow_write":self.settings.allow_write,"geometry_engine":native_kernel.engine(),
                "cad_engine":getattr(self.settings,"cad_engine","csharp") if self.settings.backend=="solidworks" else "mock"}

    @operation
    def active_document(self)->dict:
        """Identify the saved active model; real CAD document must be within workspace."""
        return self.cad.active()

    @operation
    def open_document(self,path:str,read_only:bool=True)->dict:
        """Open a workspace model; read-only by default. Referenced assembly files may also load."""
        if not read_only:
            self.settings.require_write()
            if Path(path).suffix.lower()!=".sldprt":
                raise BridgeError("Editable open currently supports standalone parts only")
        return self.cad.open_model(self._model(path),read_only)

    @operation
    def list_features(self,expected_document:str,limit:int=200)->dict:
        """List top-level feature names/types on the expected active model."""
        return self.cad.features(self._model(expected_document),self._limit(limit))

    @operation
    def list_dimensions(self,expected_document:str,limit:int=200)->dict:
        """List discoverable dimensions in system units (metres/radians); not an exhaustive tree."""
        return self.cad.dimensions(self._model(expected_document),self._limit(limit))

    @operation
    def get_dimension(self,expected_document:str,name:str)->dict:
        """Read an exact part dimension, e.g. D1@Sketch1. SI value in metres or radians."""
        return self.cad.get_dimension(self._model(expected_document,True),name)

    @operation
    def list_configurations(self,expected_document:str)->dict:
        """List available and active configurations."""
        return self.cad.configuration_names(self._model(expected_document))

    @operation
    def switch_configuration(self,expected_document:str,name:str)->dict:
        """Activate an existing part configuration and rebuild. Does not save."""
        self.settings.require_write()
        return self.cad.switch_configuration(self._model(expected_document,True),name)

    @operation
    def list_components(self,expected_document:str,limit:int=200)->dict:
        """Inspect assembly component instance names and referenced configurations."""
        return self.cad.components(self._model(expected_document),self._limit(limit))

    @operation
    def mass_properties(self,expected_document:str)->dict:
        """Read mass/volume/area/centre of mass in SI; verify assigned materials and active configuration."""
        return self.cad.mass(self._model(expected_document))

    @operation
    def preview_profile(self,profile:Profile)->dict:
        """Validate extruded profile and calculate analytic volume in mm^3, without accessing CAD."""
        return {"profile":profile.model_dump(),"volume_mm3":profile.volume_mm3(),"source":"analytic","geometry_engine":native_kernel.engine()}

    @operation
    def create_profile(self,output:str,profile:Profile)->dict:
        """Create a NEW part with rectangular/circular extruded profile and optional through holes, mm. Saves to new SLDPRT."""
        self.settings.require_write()
        path=self.settings.path(output,suffixes=(".sldprt",),new=True)
        return self.cad.create_profile(path,profile)

    @operation
    def create_flange(self,output:str,outer_mm:float,bore_mm:float,depth_mm:float,
                      bolt_circle_mm:float,bolt_diameter_mm:float,bolt_count:int)->dict:
        """Create a NEW extruded circular flange with central bore and evenly spaced through bolt holes."""
        p=flange_profile(outer_mm,bore_mm,depth_mm,bolt_circle_mm,bolt_diameter_mm,bolt_count)
        return self.create_profile(output,p)

    @operation
    def set_dimension(self,expected_document:str,name:str,value:float,unit:Literal["mm","deg","si"])->dict:
        """Change writable dimension in the current configuration and rebuild. Verify correct dimension/unit; no save."""
        self.settings.require_write()
        return self.cad.set_dimension(self._model(expected_document,True),name,self._si(value,unit))

    @operation
    def rebuild(self,expected_document:str)->dict:
        """Rebuild active part; does not save."""
        self.settings.require_write()
        return self.cad.rebuild(self._model(expected_document,True))

    @operation
    def save_part(self,expected_document:str)->dict:
        """Explicitly save the current workspace part over its existing copy. User must authorize this save."""
        self.settings.require_write()
        return self.cad.save(self._model(expected_document,True))

    @operation
    def export_model(self,expected_document:str,output:str)->dict:
        """Export active part/assembly to a NEW STEP, STL or drawing to PDF; clears selection; no overwrite."""
        self.settings.require_write()
        path=self._model(expected_document)
        target=self.settings.path(output,suffixes=(".step",".stp",".stl",".pdf"),new=True)
        return self.cad.export(path,target)

    @operation
    def sweep_dimension(self,expected_document:str,name:str,values:list[float],
                        unit:Literal["mm","deg","si"],report_csv:str,step_prefix:str|None=None)->dict:
        """Evaluate 1..50 dimension values, mass/volume and optional STEP per case. Restore original value; never save part."""
        self.settings.require_write()
        model=self._model(expected_document,True)
        if not 1<=len(values)<=50:
            raise BridgeError("Sweep supports 1..50 cases")
        target=self.settings.path(report_csv,suffixes=(".csv",),new=True)
        proposed=[self._si(v,unit) for v in values]
        outputs=[self.settings.path(f"{step_prefix}_{i:03d}.step",new=True)
                 for i in range(1,len(values)+1)] if step_prefix else [None]*len(values)
        original=self.cad.get_dimension(model,name)
        if original["read_only"]:
            raise BridgeError("Dimension is read-only")
        configuration=self.cad.configuration_names(model)["active"]
        rows=[]
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=["case","input_value","unit","value_si","mass_kg","volume_m3","step","status"])
            writer.writeheader();f.flush()
            try:
                for i,(val,si,out) in enumerate(zip(values,proposed,outputs),1):
                    if self.cad.configuration_names(model)["active"]!=configuration:
                        raise BridgeError("Active configuration changed; stop and inspect")
                    change=self.cad.set_dimension(model,name,si)
                    props=self.cad.mass(model)
                    if out:
                        self.cad.export(model,out)
                    row={"case":i,"input_value":val,"unit":unit,"value_si":change["value_si"],
                         "mass_kg":props.get("mass_kg"),"volume_m3":props.get("volume_m3"),
                         "step":str(out) if out else "", "status":"ok"}
                    writer.writerow(row);f.flush();rows.append(row)
            finally:
                if self.cad.configuration_names(model)["active"]!=configuration:
                    raise BridgeError("Configuration changed; cannot safely restore; inspect model")
                try:
                    self.cad.set_dimension(model,name,original["value_si"])
                    actual=self.cad.get_dimension(model,name)["value_si"]
                    if abs(actual-original["value_si"])>max(abs(original["value_si"])*1e-8,1e-12):
                        raise BridgeError("Restored value differs")
                except Exception as exc:
                    raise BridgeError(f"Sweep restoration failed; DO NOT save; inspect {target.name}") from exc
        return {"report":str(target),"cases_completed":len(rows),"original_restored":True,"part_saved":False}
    @operation
    def plan_grid(self,parameters:dict[str,list[float]],max_cases:int=100)->dict:
        """Plan a bounded Cartesian parameter grid; no solver run. Units supplied separately in manifests."""
        cases=grid(parameters,max_cases)
        return {"cases":cases,"count":len(cases),"solver_status":"not_run"}

    @operation
    def prepare_analysis_case(self,step_path:str,manifest_path:str,parameters:dict[str,float],
                              parameter_units:dict[str,str],notes:str="")->dict:
        """Create a solver-neutral JSON case manifest with STEP SHA256 and units; no analysis is run."""
        return make_case(self.settings,step_path,manifest_path,parameters,parameter_units,notes)
