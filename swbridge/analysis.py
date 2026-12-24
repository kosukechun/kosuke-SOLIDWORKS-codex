"""Solver-neutral case manifests and explicitly configured COMSOL batch integration."""
import csv
import hashlib
import itertools
import json
import math
import re
import subprocess
from pathlib import Path
from .config import BridgeError, Settings

def write_json_new(path:Path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2,allow_nan=False)
        f.write("\n")

def grid(parameters:dict[str,list[float]], max_cases:int=100):
    if not 1<=max_cases<=1000 or not parameters or len(parameters)>20:
        raise BridgeError("Use 1..20 parameters and a case cap of 1..1000")
    count=1
    for name,values in parameters.items():
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}",name):
            raise BridgeError(f"Invalid parameter name: {name}")
        if not values or any(not math.isfinite(v) for v in values):
            raise BridgeError("Parameter values must be finite and non-empty")
        count*=len(values)
        if count>max_cases:
            raise BridgeError(f"Grid exceeds max_cases={max_cases}")
    return [{"case_id":f"case_{i:04d}","parameters":dict(zip(parameters,vs))}
            for i,vs in enumerate(itertools.product(*parameters.values()),1)]

def make_case(settings:Settings, step_path:str, manifest_path:str, parameters:dict[str,float],
              parameter_units:dict[str,str], notes:str):
    settings.require_write()
    step=settings.path(step_path,suffixes=(".step",".stp"),exists=True)
    target=settings.path(manifest_path,suffixes=(".json",),new=True)
    if set(parameters)!=set(parameter_units) or any(not math.isfinite(v) for v in parameters.values()):
        raise BridgeError("Each finite parameter needs an explicit unit")
    if any(not unit.strip() for unit in parameter_units.values()):
        raise BridgeError("Specify units (use 1 for dimensionless)")
    with step.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    data={"schema_version":1,"geometry":str(step.relative_to(settings.workspace.resolve())),
          "geometry_sha256":sha,"geometry_format":"STEP","parameters":parameters,
          "parameter_units":parameter_units,"notes":notes,"solver_status":"not_run",
          "required_review":["geometry units","materials","physics and boundary conditions","mesh convergence","study","validation"]}
    write_json_new(target,data)
    return {"manifest":str(target),**data}

def run_comsol(settings:Settings, input_mph:str, output_mph:str, study:str|None=None, timeout:int=3600):
    """Run a prepared MPH study. No creation of physics/mesh or automatic STEP import."""
    settings.require_write()
    exe=settings.comsol_exe
    if exe is None or not exe.is_file() or exe.name.lower()!="comsolbatch.exe":
        raise BridgeError("Set SWBRIDGE_COMSOL_EXE to the installed comsolbatch.exe")
    inp=settings.path(input_mph,suffixes=(".mph",),exists=True)
    out=settings.path(output_mph,suffixes=(".mph",),new=True)
    if inp==out or not 1<=timeout<=86400:
        raise BridgeError("Use a new output and a timeout between 1 and 86400 seconds")
    if study is not None and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}",study):
        raise BridgeError("Invalid study tag")
    log=settings.path(str(out)+".log",new=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    cmd=[str(exe),"-inputfile",str(inp),"-outputfile",str(out)]
    if study:
        cmd.extend(["-study",study])
    with log.open("xb") as stream:
        try:
            result=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,
                                  cwd=out.parent,shell=False,timeout=timeout,check=False)
        except subprocess.TimeoutExpired as e:
            raise BridgeError(f"COMSOL timed out; check child processes, license and partial output: {log.name}") from e
    if result.returncode or not out.is_file() or not out.stat().st_size:
        raise BridgeError(f"COMSOL failed (exit={result.returncode}); inspect {log.name} and partial files")
    return {"output":str(out),"log":str(log),"exit_code":result.returncode,
            "note":"Batch completed; inspect solver convergence, mesh and result datasets before use"}
