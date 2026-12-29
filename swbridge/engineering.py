"""Typed engineering handoff, metric comparison, plotting and offline MP4 conversion."""
from __future__ import annotations
import csv
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
from .config import BridgeError, Settings
from .analysis import write_json_new

Positive=Annotated[float,Field(gt=0,le=1e15)]
Entities=Annotated[list[Annotated[int,Field(ge=1,le=1000000)]],Field(min_length=1,max_length=1000)]
class MaterialSpec(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    name:Annotated[str,Field(min_length=1,max_length=120)]
    domains:Entities
    density_kg_m3:Positive
    conductivity_w_m_k:Positive
    heat_capacity_j_kg_k:Positive
    young_modulus_pa:Positive
    poisson_ratio:Annotated[float,Field(gt=-1,lt=0.5)]
    @model_validator(mode="after")
    def unique(self):
        if len(set(self.domains))!=len(self.domains):raise ValueError("Duplicate domain")
        return self

class BoundarySpec(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    kind:Literal["temperature","fixed"]
    boundaries:Entities
    temperature_k:Annotated[float,Field(gt=0,le=1e6)]|None=None
    @model_validator(mode="after")
    def valid(self):
        if len(set(self.boundaries))!=len(self.boundaries):raise ValueError("Duplicate boundary")
        if (self.kind=="temperature")!=(self.temperature_k is not None):raise ValueError("Temperature only for temperature boundary")
        return self

class DesignVariable(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    name:Annotated[str,Field(min_length=1,max_length=512)]
    values:Annotated[list[float],Field(min_length=1,max_length=20)]
    unit:Literal["mm","deg","si"]

def sha256(path:Path)->str:
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def parse_materials(path:Path,limit:int=300)->dict:
    """Read names and available engineering properties, never silently convert uncertain units."""
    import xml.etree.ElementTree as ET
    if path.stat().st_size>20_000_000:raise BridgeError("Material database too large")
    data=path.read_bytes()
    # Reject DTD/entity declarations in both ordinary UTF-8 and BOM-marked UTF-16/32.
    normalized=data.replace(b"\x00",b"").upper()
    if b"<!DOCTYPE" in normalized or b"<!ENTITY" in normalized:raise BridgeError("DTD/entity declarations are not allowed")
    root=ET.fromstring(data)
    rows=[]
    def local(x):return x.tag.rsplit("}",1)[-1]
    for m in root.iter():
        if local(m)!="material":continue
        props={}
        for item in m.iter():
            tag=local(item)
            if tag in {"DENS","EX","NUXY","KX","C","SIGXT","SIGYLD"}:
                props[tag]={k:v for k,v in item.attrib.items() if k.lower() in {"value","unit","units","displayname"}}
        rows.append({"name":m.get("name",""),"properties_raw":props})
    return {"materials":rows[:limit],"count":len(rows),"truncated":len(rows)>limit,
            "note":"Raw approved .sldmat values; confirm documented units/temperature dependencies; no assumed SI conversion."}

def compare_metrics(before:dict,after:dict)->dict:
    keys=("volume_m3","mass_kg","surface_area_m2","body_count","face_count","edge_count")
    result={}
    for key in keys:
        a,b=before.get(key),after.get(key)
        if isinstance(a,bool) or isinstance(b,bool) or not isinstance(a,(int,float)) or not isinstance(b,(int,float)) or not math.isfinite(a) or not math.isfinite(b):
            raise BridgeError(f"Invalid metric {key}")
        result[key]={"before":a,"after":b,"delta":b-a,"percent":100*(b-a)/a if a else None}
    def feature_set(snapshot):
        rows=snapshot.get("features",[])
        if len(rows)>2000:return None
        return {(r["name"],r["type"]) for r in rows}
    f1,f2=feature_set(before),feature_set(after)
    return {"metrics":result,"features_added":sorted(f2-f1) if f1 is not None and f2 is not None else None,
            "features_removed":sorted(f1-f2) if f1 is not None and f2 is not None else None,
            "approximate_bounding_box_before_mm":before.get("bounding_box_mm"),
            "approximate_bounding_box_after_mm":after.get("bounding_box_mm"),
            "note":"Scalar mass/topology comparison only; equal metrics do not prove equal shapes. Bounding boxes are reference-only."}

def _java_string(value:str)->str:
    # JSON escapes quotes, backslashes and controls; ASCII escaped literals are safe in Java.
    # Reject controls/backslash-u sequences because Unicode escapes are translated before lexing.
    if any(ord(ch)<32 for ch in value) or "\\u" in value:
        raise BridgeError("Invalid Java string")
    return json.dumps(value,ensure_ascii=False)

def _ids(values:list[int])->str:return "new int[]{"+",".join(str(v) for v in values)+"}"
def _number(value:float,unit:str)->str:return _java_string(f"{value:.17g}[{unit}]")

def generate_comsol_java(step:Path,materials:list[MaterialSpec],boundaries:list[BoundarySpec])->str:
    """Fixed Java API template; no arbitrary expressions, scripts, or automatic solve.
    Boundary/domain indices must be confirmed on the exact imported geometry by a human.
    """
    domains=[x for m in materials for x in m.domains]
    if len(domains)!=len(set(domains)):raise BridgeError("Material domain assignments overlap")
    for kind in ("temperature","fixed"):
        ids=[x for b in boundaries if b.kind==kind for x in b.boundaries]
        if len(ids)!=len(set(ids)):raise BridgeError(f"Overlapping {kind} boundary assignments")
    lines=[
        "import com.comsol.model.*;",
        "import com.comsol.model.util.*;",
        "public class BridgeSetup {",
        "  public static Model run() {",
        '    Model model = ModelUtil.create("Model");',
        '    model.component().create("comp1", true);',
        '    model.component("comp1").geom().create("geom1", 3);',
        '    model.component("comp1").geom("geom1").lengthUnit("m");',
        '    model.component("comp1").geom("geom1").create("imp1", "Import");',
        f'    model.component("comp1").geom("geom1").feature("imp1").set("filename", {_java_string(str(step))});',
        '    model.component("comp1").geom("geom1").feature("imp1").importData();',
        '    model.component("comp1").geom("geom1").run();',
        '    model.component("comp1").physics().create("ht", "HeatTransfer", "geom1");',
        '    model.component("comp1").physics().create("solid", "SolidMechanics", "geom1");',
    ]
    for i,m in enumerate(materials,1):
        prefix=f'model.component("comp1").material("mat{i}")'
        lines += [f'    model.component("comp1").material().create("mat{i}", "Common");',
                  f'    {prefix}.label({_java_string(m.name)});',
                  f'    {prefix}.selection().set({_ids(m.domains)});',
                  f'    {prefix}.propertyGroup("def").set("density", {_number(m.density_kg_m3,"kg/m^3")});',
                  f'    {prefix}.propertyGroup("def").set("heatcapacity", {_number(m.heat_capacity_j_kg_k,"J/(kg*K)")});']
        k=_number(m.conductivity_w_m_k,"W/(m*K)")
        lines += [f'    {prefix}.propertyGroup("def").set("thermalconductivity", new String[]{{{k},"0","0","0",{k},"0","0","0",{k}}});',
                  f'    {prefix}.propertyGroup().create("Enu", "Young\'s modulus and Poisson\'s ratio");',
                  f'    {prefix}.propertyGroup("Enu").set("youngsmodulus", {_number(m.young_modulus_pa,"Pa")});',
                  f'    {prefix}.propertyGroup("Enu").set("poissonsratio", "{m.poisson_ratio:.17g}");']
    for i,b in enumerate(boundaries,1):
        physics="ht" if b.kind=="temperature" else "solid"
        feature="TemperatureBoundary" if b.kind=="temperature" else "Fixed"
        prefix=f'model.component("comp1").physics("{physics}")'
        lines += [f'    {prefix}.create("bc{i}", "{feature}", 2);',
                  f'    {prefix}.feature("bc{i}").selection().set({_ids(b.boundaries)});']
        if b.kind=="temperature":lines.append(f'    {prefix}.feature("bc{i}").set("T0", {_number(b.temperature_k,"K")});')
    lines += ['    // Intentionally no study, mesh, solver, or model save. Review all assignments.',
              '    return model;', '  }','  public static void main(String[] args) { run(); }','}']
    return "\n".join(lines)+"\n"

def prepare_comsol(settings:Settings,step_path:str,case_folder:str,materials:list[MaterialSpec],boundaries:list[BoundarySpec],mapping_confirmed:bool)->dict:
    settings.require_write()
    if not mapping_confirmed:raise BridgeError("Confirm COMSOL domain and boundary IDs on the exact imported geometry first")
    step=settings.path(step_path,suffixes=(".step",".stp"),exists=True)
    if not step.stat().st_size:raise BridgeError("Empty STEP")
    folder=settings.path(case_folder,new=True)
    if not folder.parent.is_dir():raise BridgeError("Create parent folder first")
    # Generate before creating anything; validate mapping and string escaping.
    source=generate_comsol_java(step,materials,boundaries)
    manifest={"schema_version":2,"geometry":str(step.relative_to(settings.workspace.resolve())),
              "geometry_sha256":sha256(step),"materials":[m.model_dump() for m in materials],
              "boundaries":[b.model_dump() for b in boundaries],"mapping_confirmed_by_user":True,
              "status":"source_generated_not_imported_not_solved",
              "review":["STEP unit and topology","domain and boundary IDs on exact import","all material coverage","physics settings","mesh and convergence","license"]}
    folder.mkdir(exist_ok=False)
    with (folder/"BridgeSetup.java").open("x",encoding="utf-8",newline="\n") as f:f.write(source)
    manifest["java_sha256"]=sha256(folder/"BridgeSetup.java")
    write_json_new(folder/"case.json",manifest)
    return {"folder":str(folder),"manifest":str(folder/"case.json"),"java":str(folder/"BridgeSetup.java"),
            "status":manifest["status"],"note":"COMSOL Java model source, not MPH. Compile with installed COMSOL and review; no solver run."}

def csv_plot_svg(source:Path,target:Path,skip_rows:int,x_column:int,y_column:int,x_label:str,y_label:str)->dict:
    """Read a numeric series from native CSV and create an offline SVG graph."""
    import html
    if source.stat().st_size>20_000_000:raise BridgeError("CSV too large")
    try:
        content=source.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        content=source.read_text(encoding="cp932")
    rows=list(csv.reader(content.splitlines()))
    points=[]
    for row in rows[skip_rows:]:
        if not any(row):continue
        try:x,y=float(row[x_column]),float(row[y_column])
        except (ValueError,IndexError) as e:raise BridgeError("Non-numeric row; confirm CSV header and column index") from e
        if not (math.isfinite(x) and math.isfinite(y)):raise BridgeError("Nonfinite series")
        points.append((x,y))
    if not 2<=len(points)<=100000:raise BridgeError("2..100000 points required")
    xmin,xmax=min(x for x,y in points),max(x for x,y in points)
    ymin,ymax=min(y for x,y in points),max(y for x,y in points)
    if xmax==xmin:xmax=xmin+1
    if ymax==ymin:ymax=ymin+1
    X=lambda v:90+(v-xmin)/(xmax-xmin)*810
    Y=lambda v:420-(v-ymin)/(ymax-ymin)*360
    data=" ".join(f"{X(x):.3f},{Y(y):.3f}" for x,y in points)
    out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 500">','<rect width="960" height="500" fill="white"/>',
         '<g font-family="sans-serif" font-size="14" fill="#203047">']
    for i in range(6):
        x=xmin+(xmax-xmin)*i/5;y=ymin+(ymax-ymin)*i/5
        out += [f'<path d="M{X(x):.2f} 60V420 M90 {Y(y):.2f}H900" stroke="#dbe3eb" fill="none"/>',
                f'<text x="{X(x):.2f}" y="444" text-anchor="middle">{x:.5g}</text>',
                f'<text x="80" y="{Y(y)+4:.2f}" text-anchor="end">{y:.5g}</text>']
    out += [f'<polyline points="{data}" fill="none" stroke="#1565c0" stroke-width="2"/>',
            f'<text x="495" y="477" text-anchor="middle">{html.escape(x_label)}</text>',
            f'<text x="24" y="240" text-anchor="middle" transform="rotate(-90 24 240)">{html.escape(y_label)}</text>','</g></svg>']
    with target.open("x",encoding="utf-8") as f:f.write("\n".join(out))
    return {"path":str(target),"points":len(points),"x_range":[xmin,xmax],"y_range":[ymin,ymax],"note":"Axes/units supplied by user from native data; no physics validation."}

def convert_avi(settings:Settings,source:Path,target:Path,timeout:int)->dict:
    """Use only a user-configured approved FFmpeg executable. Never invoke a shell."""
    settings.require_write()
    executable=settings.ffmpeg_exe
    if executable is None or not executable.is_file() or executable.name.lower() not in {"ffmpeg.exe","ffmpeg"}:
        raise BridgeError("Set SWBRIDGE_FFMPEG_EXE to an approved local FFmpeg executable")
    with source.open("rb") as f:header=f.read(12)
    if header[:4]!=b"RIFF" or header[8:12]!=b"AVI ":raise BridgeError("Input not RIFF AVI")
    cmd=[str(executable),"-nostdin","-n","-hide_banner","-loglevel","error","-i",str(source),"-map","0:v:0","-an",
         "-c:v","libx264","-pix_fmt","yuv420p","-vf","scale=trunc(iw/2)*2:trunc(ih/2)*2","-movflags","+faststart",str(target)]
    try:r=subprocess.run(cmd,cwd=target.parent,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,check=False)
    except subprocess.TimeoutExpired as exc:raise BridgeError("FFmpeg timed out; inspect partial output before retry") from exc
    if r.returncode or not target.is_file() or target.stat().st_size<16:
        raise BridgeError(f"FFmpeg failed with exit={r.returncode}; inspect approved codec and partial output")
    with target.open("rb") as f:h=f.read(16)
    if h[4:8]!=b"ftyp":raise BridgeError("MP4 container header verification failed")
    # Decode the entire video to null; verifies stream decodability, not visual correctness.
    r=subprocess.run([str(executable),"-nostdin","-hide_banner","-loglevel","error","-xerror","-i",str(target),"-map","0:v:0","-f","null","-"],
                     cwd=target.parent,stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,check=False)
    if r.returncode:raise BridgeError("MP4 decode validation failed; inspect output")
    return {"path":str(target),"bytes":target.stat().st_size,"decode_verified":True,"original_avi_kept":True}
