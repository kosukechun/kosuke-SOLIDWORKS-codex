"""One typed operation layer for MCP, CLI and Python SDK usage."""
from pathlib import Path
from math import isfinite, radians
from threading import RLock
from functools import wraps
import csv
import os
import stat
from typing import Annotated
from typing import Literal
from pydantic import validate_call, ConfigDict, Field
from .config import Settings, BridgeError
from .backend import CADBackend, MockBackend
from .solidworks import SolidWorksBackend
from .csharp_backend import CSharpBackend
from . import native_kernel
from .geometry import Profile, flange_profile
from .analysis import grid, make_case
from .assembly import ComponentPlacement, MateReference
from .engineering import (MaterialSpec, BoundarySpec, DesignVariable, parse_materials, compare_metrics,
    prepare_comsol, csv_plot_svg, convert_avi)
from .analysis import write_json_new
import json
import itertools

CAD_EXT=(".sldprt",".sldasm",".slddrw")
MODEL_EXT=(".sldprt",".sldasm")
PositionMM=Annotated[float, Field(ge=-1e6,le=1e6)]
TOOLS=("status","active_document","open_document","list_features","list_dimensions","get_dimension",
       "list_configurations","switch_configuration","list_components","mass_properties","preview_profile","create_profile",
       "create_flange","set_dimension","rebuild","save_part","export_model","sweep_dimension",
       "plan_grid","prepare_analysis_case",
       "list_cad_files","document_dependencies","copy_document","create_assembly","add_components",
       "move_component","set_component_suppressed","save_assembly",
       "list_mate_references","list_mates","add_mate","rotate_component","replace_component",
       "check_interference","check_collision_path","get_component_color","set_component_color",
       "get_bom","export_bom_csv","insert_bom_table","list_motion_studies","create_motion_animation","calculate_motion_study","export_motion_video",
       "list_materials","get_part_material","set_part_material","list_part_edges","add_fillet","add_chamfer",
       "add_loft","add_sweep","shape_snapshot","compare_shapes","optimize_dimensions","prepare_comsol_handoff",
       "list_motion_plots","export_motion_plot","plot_motion_csv","convert_motion_mp4")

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
    def _assembly_capable(self):
        if self.settings.backend == "solidworks" and self.settings.cad_engine != "csharp":
            raise BridgeError("This operation requires the hybrid C# CAD engine; rebuild/reconfigure it.")
    def _assembly(self,path):
        self._assembly_capable()
        return self.settings.path(path,suffixes=(".sldasm",),exists=self.settings.backend!="mock")
    def _part_or_assembly(self,path):
        p=self.settings.path(path,suffixes=MODEL_EXT,exists=self.settings.backend!="mock")
        if p.suffix.lower()==".sldasm": self._assembly_capable()
        return p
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
        """Open an explicitly selected saved workspace CAD file. Read-only by default; checks real path and reports active/read-only state (C#)."""
        p=self._model(path)
        if not read_only:
            self.settings.require_write()
            self._part_or_assembly(path)
        return self.cad.open_model(p,read_only)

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
        """Activate an existing part or assembly configuration and rebuild. Does not save."""
        self.settings.require_write()
        return self.cad.switch_configuration(self._part_or_assembly(expected_document),name)

    @operation
    def list_components(self,expected_document:str,limit:int=200,
                        offset:Annotated[int,Field(ge=0,le=1000000)]=0,top_level_only:bool=False)->dict:
        """Inspect assembly instances including nested references, with pagination. C# reports positions (mm), fixed/suppression state and source paths when available."""
        path=self.settings.path(expected_document,suffixes=(".sldasm",),exists=self.settings.backend!="mock")
        if self.settings.backend=="solidworks" and self.settings.cad_engine=="python" and (offset or top_level_only):
            self._assembly_capable()
        return self.cad.components(path,self._limit(limit),offset,top_level_only)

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
        """Rebuild active part or assembly; does not save."""
        self.settings.require_write()
        return self.cad.rebuild(self._part_or_assembly(expected_document))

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
    def list_cad_files(self,folder:str=".",limit:int=100,recursive:bool=False)->dict:
        """List approved workspace CAD filenames only. No file content, no outside folders; choose recursion explicitly."""
        self._limit(limit)
        root=self.settings.workspace.resolve()
        start=root if folder=="." else self.settings.path(folder)
        if not start.is_dir():
            raise BridgeError("Workspace folder not found")
        # Do not descend into symlinks or Windows junctions/reparse points.
        def safe(p):
            try:
                st=p.lstat()
                return not p.is_symlink() and not (getattr(st,"st_file_attributes",0)&getattr(stat,"FILE_ATTRIBUTE_REPARSE_POINT",0x400)) and p.resolve().is_relative_to(root)
            except OSError:
                return False
        if folder!=".":
            raw=root/Path(folder)
            if any(not safe(q) for q in [raw,*[p for p in raw.parents if p.is_relative_to(root) and p!=root]]):
                raise BridgeError("Linked workspace folders are not supported")
        rows=[]; scanned=0; truncated=False
        for directory,dirs,files in os.walk(start,followlinks=False):
            current=Path(directory)
            if not recursive: dirs[:]=[]
            else: dirs[:]=sorted(d for d in dirs if safe(current/d))
            scanned+=len(dirs)
            for name in sorted(files):
                scanned+=1
                if scanned>20000:
                    truncated=True; break
                p=current/name
                if p.suffix.lower() not in CAD_EXT or not safe(p) or not p.is_file():
                    continue
                if len(rows)==limit:
                    truncated=True; break
                rows.append({"path":p.relative_to(root).as_posix(),"type":{".sldprt":"part",".sldasm":"assembly",".slddrw":"drawing"}[p.suffix.lower()]})
            if truncated or scanned>20000:
                truncated=True; break
        return {"files":rows,"truncated":truncated,"folder":start.relative_to(root).as_posix(),"recursive":recursive}

    @operation
    def document_dependencies(self,path:str)->dict:
        """Inspect saved SOLIDWORKS references before opening. Reports missing/outside-workspace references without exposing their paths."""
        self._assembly_capable()
        return self.cad.dependencies(self._model(path))

    @operation
    def copy_document(self,source:str,output:str)->dict:
        """Copy a saved standalone part or assembly file to a NEW name in its same folder. Assembly references remain shared; not Pack and Go. No unsaved changes copied."""
        self.settings.require_write()
        self._assembly_capable()
        original=self.settings.path(source,suffixes=MODEL_EXT,exists=self.settings.backend!="mock")
        target=self.settings.path(output,suffixes=(original.suffix.lower(),),new=True)
        if target.parent!=original.parent:
            raise BridgeError("Copy must remain in the same folder; use SOLIDWORKS Pack and Go for independent references")
        return self.cad.copy_document(original,target)

    @operation
    def create_assembly(self,output:str)->dict:
        """Create a NEW empty SLDASM from the configured blank assembly template and save it. Add components separately."""
        self.settings.require_write()
        self._assembly_capable()
        path=self.settings.path(output,suffixes=(".sldasm",),new=True)
        return self.cad.create_assembly(path)

    @operation
    def add_components(self,expected_document:str,expected_configuration:str,
                       components:Annotated[list[ComponentPlacement],Field(min_length=1,max_length=50)])->dict:
        """Add external saved parts/subassemblies to the exact active assembly/configuration, at absolute XYZ mm, identity rotation. Does not save or create mates. All sources must be in workspace."""
        self.settings.require_write()
        assembly=self._assembly(expected_document)
        placements=[]
        for c in components:
            source=self.settings.path(c.path,suffixes=MODEL_EXT,exists=self.settings.backend!="mock")
            if source==assembly:
                raise BridgeError("Cannot insert an assembly into itself")
            placements.append({**c.model_dump(),"path":str(source)})
        return self.cad.add_components(assembly,expected_configuration,placements)

    @operation
    def move_component(self,expected_document:str,expected_configuration:str,component_name:str,
                       x_mm:PositionMM,y_mm:PositionMM,z_mm:PositionMM)->dict:
        """Move an exact free, resolved, unmated top-level component to absolute XYZ mm; preserve rotation. No save; fixed/mated components refused."""
        self.settings.require_write()
        return self.cad.move_component(self._assembly(expected_document),expected_configuration,component_name,x_mm,y_mm,z_mm)

    @operation
    def set_component_suppressed(self,expected_document:str,expected_configuration:str,
                                 component_name:str,suppressed:bool)->dict:
        """Suppress or resolve an exact external top-level part in the active assembly configuration. No deletion or save; mates may be affected."""
        self.settings.require_write()
        return self.cad.set_component_suppressed(self._assembly(expected_document),expected_configuration,component_name,suppressed)

    @operation
    def save_assembly(self,expected_document:str,expected_configuration:str)->dict:
        """Explicitly save only the active approved assembly copy, not its referenced part documents. Requires user authorization."""
        self.settings.require_write()
        return self.cad.save_assembly(self._assembly(expected_document),expected_configuration)

    def _advanced(self,method:str,expected_document:str,expected_configuration:str,*,write:bool=False,**args):
        if write:
            self.settings.require_write()
        path=self._assembly(expected_document)
        if not expected_configuration.strip():
            raise BridgeError("Exact active assembly configuration required")
        if self.settings.backend=="mock":
            raise BridgeError("This operation needs real SOLIDWORKS and the C# engine (protocol 4); mock cannot verify CAD geometry, BOM, appearance or motion.")
        return self.cad.advanced(method,path,expected_configuration,**args)

    @operation
    def list_mate_references(self,expected_document:str,expected_configuration:str,component_name:str,
                             include_faces:bool=False,limit:Annotated[int,Field(ge=1,le=1000)]=200)->dict:
        """List exact named reference planes/axes and optionally planar/cylindrical persistent face IDs of a top-level resolved component. Confirm geometrical intent before adding mates."""
        return self._advanced("list_mate_references",expected_document,expected_configuration,name=component_name,include_faces=include_faces,limit=limit)

    @operation
    def list_mates(self,expected_document:str,expected_configuration:str)->dict:
        """List root assembly MateGroup feature names. Inspect the solver state in SOLIDWORKS."""
        return self._advanced("list_mates",expected_document,expected_configuration)

    @operation
    def add_mate(self,expected_document:str,expected_configuration:str,first:MateReference,second:MateReference,
                 mate_type:Literal["coincident","concentric","parallel","perpendicular","tangent","distance","angle"],
                 alignment:Literal["closest","aligned","anti_aligned"]="closest",
                 distance_mm:Annotated[float,Field(ge=0,le=1e6)]=0,
                 angle_deg:Annotated[float,Field(ge=0,le=180)]=0,flip:bool=False,lock_rotation:bool=False)->dict:
        """Create a real SOLIDWORKS mate between two explicit component references discovered by list_mate_references. No save; confirm requested mate and alignment. Only concentric mate can lock rotation."""
        if first.component_name==second.component_name:
            raise BridgeError("Choose references on two different component instances")
        if (mate_type!="distance" and distance_mm!=0) or (mate_type!="angle" and angle_deg!=0) or (lock_rotation and mate_type!="concentric"):
            raise BridgeError("Distance/angle/lock_rotation must correspond to mate type")
        return self._advanced("add_mate",expected_document,expected_configuration,write=True,
                              first=first.model_dump(),second=second.model_dump(),mate_type=mate_type,
                              alignment=alignment,distance_mm=distance_mm,angle_deg=angle_deg,flip=flip,lock_rotation=lock_rotation)

    @operation
    def rotate_component(self,expected_document:str,expected_configuration:str,component_name:str,
                         axis:Literal["x","y","z"],angle_deg:Annotated[float,Field(ge=-360,le=360)])->dict:
        """Incrementally rotate free unmated resolved top-level component about an assembly XYZ axis through its own origin (right-hand rule, degrees); translation preserved, no save."""
        return self._advanced("rotate_component",expected_document,expected_configuration,write=True,name=component_name,axis=axis,angle_deg=angle_deg)

    @operation
    def replace_component(self,expected_document:str,expected_configuration:str,component_name:str,replacement_path:str,
                          replacement_configuration:Annotated[str,Field(min_length=1)],reattach_mates:bool=False)->dict:
        """Replace one top-level instance reference with an approved saved file of the same CAD type and different filename. Specify replacement configuration. Explicit reattach_mates required for mated components; inspect solver; no save."""
        self.settings.require_write()
        target=self.settings.path(replacement_path,suffixes=MODEL_EXT,exists=True)
        return self._advanced("replace_component",expected_document,expected_configuration,write=True,name=component_name,target=str(target),
                              replacement_configuration=replacement_configuration,reattach_mates=reattach_mates)

    @operation
    def check_interference(self,expected_document:str,expected_configuration:str,include_touching:bool=False)->dict:
        """Run native static SOLIDWORKS interference detection for active configuration, including hidden components; volume mm^3. Suppressed excluded; unresolved refused."""
        return self._advanced("check_interference",expected_document,expected_configuration,include_touching=include_touching)

    @operation
    def check_collision_path(self,expected_document:str,expected_configuration:str,component_name:str,
                             x_mm:PositionMM,y_mm:PositionMM,z_mm:PositionMM,
                             samples:Annotated[int,Field(ge=2,le=100)]=21,include_touching:bool=False)->dict:
        """Check discrete hypothetical translation poses from current position to absolute XYZ mm using SOLIDWORKS transform interference API. Does not move CAD component, solve mates, or guarantee collision-free motion."""
        return self._advanced("check_collision_path",expected_document,expected_configuration,
                              name=component_name,x_mm=x_mm,y_mm=y_mm,z_mm=z_mm,samples=samples,include_touching=include_touching)

    @operation
    def get_component_color(self,expected_document:str,expected_configuration:str,component_name:str)->dict:
        """Read instance-level appearance parameters for the active configuration (not physical material)."""
        return self._advanced("get_component_color",expected_document,expected_configuration,name=component_name)

    @operation
    def set_component_color(self,expected_document:str,expected_configuration:str,component_name:str,
                            color:Annotated[str,Field(pattern=r"^#[0-9a-fA-F]{6}$")],
                            transparency:Annotated[float,Field(ge=0,le=1)]=0)->dict:
        """Set a single top-level assembly instance's RGB appearance (#RRGGBB) and transparency (0 opaque, 1 transparent) in current configuration; no model save."""
        return self._advanced("set_component_color",expected_document,expected_configuration,write=True,
                              name=component_name,color=color,transparency=transparency)

    @operation
    def get_bom(self,expected_document:str,expected_configuration:str,scope:Literal["top_level","parts_only"]="parts_only")->dict:
        """Generate an instance-count BOM grouped by exact file and referenced configuration; omit suppressed/BOM-excluded branches. Not native BOM table formatting or weldment cut list."""
        return self._advanced("get_bom",expected_document,expected_configuration,scope=scope)

    @operation
    def export_bom_csv(self,expected_document:str,expected_configuration:str,output:str,
                       scope:Literal["top_level","parts_only"]="parts_only")->dict:
        """Create NEW Excel-readable UTF-8 BOM CSV for the active configuration. Never overwrite or save the CAD model."""
        self.settings.require_write()
        target=self.settings.path(output,suffixes=(".csv",),new=True)
        result=self.get_bom(expected_document,expected_configuration,scope)
        rows=result.get("rows")
        if not isinstance(rows,list) or len(rows)!=result.get("distinct_rows") or len(rows)>10000:
            raise BridgeError("Incomplete or invalid BOM response")
        fields=("file_name","path","configuration","quantity")
        def excel_safe(value):
            # Prevent a CAD name or configuration from being treated as an Excel formula.
            return "'"+value if value.lstrip().startswith(("=","+","-","@")) or value.startswith(("\t","\r","\n")) else value
        verified=[]
        for row in rows:
            if not isinstance(row,dict) or any(not isinstance(row.get(k),str) for k in fields[:3]) or type(row.get("quantity")) is not int or row["quantity"]<1:
                raise BridgeError("Invalid BOM row")
            p=self.settings.path(row["path"],suffixes=MODEL_EXT,exists=True)
            if p.name!=row["file_name"]:
                raise BridgeError("BOM source filename mismatch")
            verified.append({**{k:excel_safe(row[k]) for k in fields[:3]},"quantity":row["quantity"]})
        if sum(r["quantity"] for r in verified)!=result.get("total_quantity"):
            raise BridgeError("BOM quantity mismatch")
        with target.open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=fields)
            writer.writeheader()
            writer.writerows(verified)
        return {"path":str(target),"rows":len(verified),"total_quantity":result["total_quantity"],"scope":scope,"cad_saved":False}

    @operation
    def insert_bom_table(self,expected_document:str,expected_configuration:str,bom_template:str,
                         scope:Literal["top_level","parts_only","indented"]="parts_only",
                         x_mm:PositionMM=0,y_mm:PositionMM=0)->dict:
        """Insert an actual SOLIDWORKS assembly BOM table using approved .sldbomtbt template in workspace and exact active configuration. No save."""
        self.settings.require_write()
        template=self.settings.path(bom_template,suffixes=(".sldbomtbt",),exists=True)
        return self._advanced("insert_bom_table",expected_document,expected_configuration,write=True,
                              template=str(template),scope=scope,x_mm=x_mm,y_mm=y_mm)

    @operation
    def list_motion_studies(self,expected_document:str,expected_configuration:str)->dict:
        """List actual SOLIDWORKS Motion Study tabs and type/duration/playing state (not simulated by mock)."""
        return self._advanced("list_motion_studies",expected_document,expected_configuration)

    @operation
    def create_motion_animation(self,expected_document:str,expected_configuration:str,
                                study_name:Annotated[str,Field(min_length=1,max_length=100)],
                                animation:Literal["turntable","explode","collapse"]="turntable",
                                duration_sec:Annotated[float,Field(ge=1,le=120)]=10,
                                axis:Literal["x","y","z"]="y",rotations:Annotated[int,Field(ge=1,le=10)]=1,
                                direction:Literal["clockwise","counterclockwise"]="clockwise")->dict:
        """Create a NEW native Motion Study tab (Animation), with view rotation or existing exploded/collapsed view sequence. No motor or physical simulation; no save of model."""
        return self._advanced("create_motion_animation",expected_document,expected_configuration,write=True,study_name=study_name,
                              animation=animation,duration_sec=duration_sec,axis=axis,rotations=rotations,direction=direction)

    @operation
    def calculate_motion_study(self,expected_document:str,expected_configuration:str,study_name:str)->dict:
        """Explicitly calculate an existing native Motion Study. Requires configured study/license. No automatic physical validation, no save."""
        return self._advanced("calculate_motion_study",expected_document,expected_configuration,write=True,study_name=study_name)

    @operation
    def export_motion_video(self,expected_document:str,expected_configuration:str,study_name:str,
                            output:str,fps:Annotated[float,Field(ge=1,le=60)]=24)->dict:
        """Export an existing native Motion Study to NEW AVI using SOLIDWORKS screen renderer. Does not create motor, recalculate solver, or save model. May activate study/timeline; requires write permission."""
        self.settings.require_write()
        target=self.settings.path(output,suffixes=(".avi",),new=True)
        return self._advanced("export_motion_video",expected_document,expected_configuration,write=True,study_name=study_name,target=str(target),fps=fps)

    def _part_advanced(self,method,expected_document,expected_configuration,*,write=False,**args):
        if write:self.settings.require_write()
        self._assembly_capable()
        if self.settings.backend=="mock":
            raise BridgeError("Real SOLIDWORKS C# protocol 4 required; mock does not verify feature geometry")
        if not expected_configuration.strip():raise BridgeError("Exact active configuration required")
        return self.cad.advanced(method,self._model(expected_document,True),expected_configuration,**args)

    @operation
    def list_materials(self,database:str,limit:Annotated[int,Field(ge=1,le=1000)]=300)->dict:
        """Read material names and RAW engineering property entries from an approved workspace .sldmat file. Verify units, not a material recommendation."""
        return parse_materials(self.settings.path(database,suffixes=(".sldmat",),exists=True),limit)

    @operation
    def get_part_material(self,expected_document:str,expected_configuration:str)->dict:
        """Read physical part material and database for exact active configuration; separate from appearance."""
        return self._part_advanced("get_part_material",expected_document,expected_configuration)

    @operation
    def set_part_material(self,expected_document:str,expected_configuration:str,database:str,material:str)->dict:
        """Assign an exact physical material from approved .sldmat to the active part configuration, rebuild and read back. No save. Does not set Simulation-specific material."""
        self.settings.require_write()
        db=self.settings.path(database,suffixes=(".sldmat",),exists=True)
        return self._part_advanced("set_part_material",expected_document,expected_configuration,write=True,database=str(db),material=material)

    @operation
    def list_part_edges(self,expected_document:str,expected_configuration:str,selected_only:bool=False,
                        limit:Annotated[int,Field(ge=1,le=1000)]=200)->dict:
        """List persistent edge IDs and endpoint coordinates in mm. selected_only reads edges selected manually in SOLIDWORKS; confirm visually before feature creation."""
        return self._part_advanced("list_part_edges",expected_document,expected_configuration,selected_only=selected_only,limit=limit)

    @operation
    def add_fillet(self,expected_document:str,expected_configuration:str,
                   edge_ids:Annotated[list[str],Field(min_length=1,max_length=100)],
                   radius_mm:Annotated[float,Field(gt=0,le=1e6)])->dict:
        """Create constant-radius fillet using exact edge IDs from current configuration. Rebuild and verify feature error. No automatic save."""
        if len(set(edge_ids))!=len(edge_ids):raise BridgeError("Distinct edges required")
        return self._part_advanced("add_fillet",expected_document,expected_configuration,write=True,edge_ids=edge_ids,size_mm=radius_mm)

    @operation
    def add_chamfer(self,expected_document:str,expected_configuration:str,
                    edge_ids:Annotated[list[str],Field(min_length=1,max_length=100)],
                    distance_mm:Annotated[float,Field(gt=0,le=1e6)])->dict:
        """Create equal-offset edge chamfer; explicit edge IDs only, no save."""
        if len(set(edge_ids))!=len(edge_ids):raise BridgeError("Distinct edges required")
        return self._part_advanced("add_chamfer",expected_document,expected_configuration,write=True,edge_ids=edge_ids,size_mm=distance_mm)

    @operation
    def add_loft(self,expected_document:str,expected_configuration:str,
                 profiles:Annotated[list[str],Field(min_length=2,max_length=20)],merge:bool=True)->dict:
        """Create solid loft from ordered existing closed sketch feature names. No guide curves, thin walls or automatic sketch generation; no save."""
        if len(set(profiles))!=len(profiles):raise BridgeError("Distinct sketches required")
        return self._part_advanced("add_loft",expected_document,expected_configuration,write=True,profiles=profiles,merge=merge)

    @operation
    def add_sweep(self,expected_document:str,expected_configuration:str,profile:str,sweep_path:str,merge:bool=True)->dict:
        """Create solid sweep from an existing closed profile sketch and distinct existing path sketch. No save."""
        if profile==sweep_path:raise BridgeError("Distinct sketches required")
        return self._part_advanced("add_sweep",expected_document,expected_configuration,write=True,profiles=[profile],sweep_path=sweep_path,merge=merge)

    @operation
    def shape_snapshot(self,expected_document:str,expected_configuration:str,output:str)->dict:
        """Save new JSON snapshot of part volume, mass, surface area, solid body/face/edge counts and approximate bounds. No model save."""
        self.settings.require_write()
        target=self.settings.path(output,suffixes=(".json",),new=True)
        data=self._part_advanced("shape_metrics",expected_document,expected_configuration)
        # Validate numeric metric structure before creating file.
        compare_metrics(data,data)
        write_json_new(target,{"schema_version":1,"kind":"shape_metrics","metrics":data})
        return {"path":str(target),"metrics":data}

    @operation
    def compare_shapes(self,before:str,after:str)->dict:
        """Compare two saved shape metric JSON snapshots. Not a boolean geometry difference or proof of geometric equivalence."""
        def read(path):
            p=self.settings.path(path,suffixes=(".json",),exists=True)
            if p.stat().st_size>1000000:raise BridgeError("Snapshot exceeds size limit")
            obj=json.loads(p.read_text(encoding="utf-8"))
            if obj.get("schema_version")!=1 or obj.get("kind")!="shape_metrics":raise BridgeError("Not a shape snapshot")
            return obj["metrics"]
        return compare_metrics(read(before),read(after))

    @operation
    def optimize_dimensions(self,expected_document:str,expected_configuration:str,
                            variables:Annotated[list[DesignVariable],Field(min_length=1,max_length=6)],
                            objective:Literal["min_mass","min_volume","max_volume"],report_csv:str,
                            volume_min_m3:Annotated[float,Field(ge=0)]|None=None,
                            volume_max_m3:Annotated[float,Field(gt=0)]|None=None,
                            max_cases:Annotated[int,Field(ge=1,le=100)]=30)->dict:
        """Evaluate a bounded grid of existing driving dimensions with volume constraints. Rank real CAD mass/volume; restore all original values, never save or apply optimal case. No thermal/structural optimization."""
        self.settings.require_write();self._assembly_capable()
        if self.settings.backend=="mock":raise BridgeError("Real CAD required for design optimization")
        if len({v.name for v in variables})!=len(variables):raise BridgeError("Distinct dimensions required")
        if volume_min_m3 is not None and volume_max_m3 is not None and volume_min_m3>volume_max_m3:raise BridgeError("Volume constraints reversed")
        count=1
        for v in variables:count*=len(v.values)
        if count>max_cases:raise BridgeError("Grid exceeds max_cases")
        target=self.settings.path(report_csv,suffixes=(".csv",),new=True)
        model=self._model(expected_document,True)
        def config():
            if self.cad.configuration_names(model)["active"]!=expected_configuration:raise BridgeError("Active configuration changed; inspect")
        config()
        original={}
        for v in variables:
            d=self.cad.get_dimension(model,v.name)
            if d["read_only"]:raise BridgeError("Driving dimension is read-only")
            original[v.name]=d["value_si"]
        baseline=self._part_advanced("shape_metrics",expected_document,expected_configuration)
        if objective=="min_mass":
            material=self._part_advanced("get_part_material",expected_document,expected_configuration)
            if not material.get("assigned"):raise BridgeError("Assign and verify physical material before min_mass")
        rows=[];best=None;touched=False
        target.parent.mkdir(parents=True,exist_ok=True)
        try:
            for i,values in enumerate(itertools.product(*(v.values for v in variables)),1):
                config()
                requested={v.name:self._si(value,v.unit) for v,value in zip(variables,values)}
                touched=True
                for name,value in requested.items():self.cad.set_dimension(model,name,value)
                config()
                for name,value in requested.items():
                    if abs(self.cad.get_dimension(model,name)["value_si"]-value)>max(abs(value)*1e-8,1e-12):raise BridgeError("Dependent dimension changed; grid interrupted")
                props=self._part_advanced("shape_metrics",expected_document,expected_configuration)
                volume,mass=props["volume_m3"],props["mass_kg"]
                if not(isfinite(volume) and volume>0 and isfinite(mass) and mass>=0):raise BridgeError("Invalid mass/volume")
                feasible=(volume_min_m3 is None or volume>=volume_min_m3) and (volume_max_m3 is None or volume<=volume_max_m3)
                score=mass if objective=="min_mass" else volume if objective=="min_volume" else -volume
                row={"case":i,"dimensions_si":json.dumps(requested,ensure_ascii=False),"volume_m3":volume,"mass_kg":mass,"feasible":feasible,"score":score}
                rows.append(row)
                if feasible and (best is None or score<best["score"]):best=row
        finally:
            if touched:
                try:
                    config()
                    for name,value in original.items():self.cad.set_dimension(model,name,value)
                    config()
                    for name,value in original.items():
                        if abs(self.cad.get_dimension(model,name)["value_si"]-value)>max(abs(value)*1e-8,1e-12):raise BridgeError("Restore mismatch")
                    restored=self._part_advanced("shape_metrics",expected_document,expected_configuration)
                    delta=compare_metrics(baseline,restored)["metrics"]
                    for key,m in delta.items():
                        if abs(m["delta"])>max(abs(m["before"])*1e-7,1e-12):raise BridgeError("Restored geometry metric differs")
                except Exception as exc:raise BridgeError("Restoration could not be verified. DO NOT save; inspect SOLIDWORKS.") from exc
        with target.open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=["case","dimensions_si","volume_m3","mass_kg","feasible","score"])
            writer.writeheader();writer.writerows(rows)
        return {"path":str(target),"cases":len(rows),"best":best,"objective":objective,"original_restored":True,"model_saved":False,
                "note":"Discrete design grid only; material, manufacturing, load constraints and solver validation are separate."}

    @operation
    def prepare_comsol_handoff(self,step_path:str,case_folder:str,
                               materials:Annotated[list[MaterialSpec],Field(min_length=1,max_length=100)],
                               boundaries:Annotated[list[BoundarySpec],Field(min_length=0,max_length=100)],
                               mapping_confirmed:bool=False)->dict:
        """Generate local COMSOL Java API setup and JSON manifest for STEP, SI materials, temperature and fixed constraints using user-confirmed COMSOL entity IDs. Never run a solver or guess entity IDs."""
        return prepare_comsol(self.settings,step_path,case_folder,materials,boundaries,mapping_confirmed)

    @operation
    def list_motion_plots(self,expected_document:str,expected_configuration:str,study_name:str)->dict:
        """List existing plots in calculated Motion Analysis study. No solver calculation."""
        return self._advanced("list_motion_plots",expected_document,expected_configuration,study_name=study_name)

    @operation
    def export_motion_plot(self,expected_document:str,expected_configuration:str,study_name:str,plot_name:str,output:str)->dict:
        """Export exact existing calculated Motion Analysis plot to NEW native CSV. Units and axes are as configured in SOLIDWORKS."""
        self.settings.require_write()
        target=self.settings.path(output,suffixes=(".csv",),new=True)
        return self._advanced("export_motion_plot",expected_document,expected_configuration,write=True,study_name=study_name,plot_name=plot_name,target=str(target))

    @operation
    def plot_motion_csv(self,source:str,output:str,skip_rows:Annotated[int,Field(ge=0,le=100)]=1,
                        x_column:Annotated[int,Field(ge=0,le=100)]=0,y_column:Annotated[int,Field(ge=0,le=100)]=1,
                        x_label:str="X (check units)",y_label:str="Y (check units)")->dict:
        """Render a numeric CSV series into a NEW SVG chart. Column indices are zero-based; confirm units/header before plotting."""
        self.settings.require_write()
        src=self.settings.path(source,suffixes=(".csv",),exists=True)
        target=self.settings.path(output,suffixes=(".svg",),new=True)
        return csv_plot_svg(src,target,skip_rows,x_column,y_column,x_label,y_label)

    @operation
    def convert_motion_mp4(self,source:str,output:str,timeout:Annotated[int,Field(ge=1,le=86400)]=600)->dict:
        """Convert existing local AVI to NEW MP4 using approved local FFmpeg, then verify decoding. Keep AVI and do not modify CAD."""
        self.settings.require_write()
        src=self.settings.path(source,suffixes=(".avi",),exists=True)
        target=self.settings.path(output,suffixes=(".mp4",),new=True)
        return convert_avi(self.settings,src,target,timeout)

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
