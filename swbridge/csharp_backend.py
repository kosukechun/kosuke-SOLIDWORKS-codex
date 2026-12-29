"""C# CAD backend. Persistent stdio worker or optional Python.NET in-process bridge."""
from __future__ import annotations

import atexit
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import threading
from .config import BridgeError, Settings

ROOT = Path(sys.executable).resolve().parent if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]

class StdioTransport:
    def __init__(self, command: list[str], env: dict[str,str], timeout: float = 180):
        self.command,self.env,self.timeout=command,env,timeout
        self.proc=None
        self.responses=queue.Queue()
        self.poisoned=False

    def _start(self):
        self.proc=subprocess.Popen(self.command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                   stderr=None,text=True,encoding="utf-8",bufsize=1,env=self.env)
        def reader():
            try:
                for line in self.proc.stdout:
                    self.responses.put(line)
            finally:
                self.responses.put(None)
        threading.Thread(target=reader,daemon=True,name="cad-worker-reader").start()

    def invoke(self,message:str)->str:
        if self.poisoned:
            raise BridgeError("Worker state is uncertain; stop this session and inspect SOLIDWORKS before restart")
        if self.proc is None:
            self._start()
        if self.proc.poll() is not None:
            self.poisoned=True
            raise BridgeError("C# worker exited; inspect SOLIDWORKS, then restart session")
        try:
            self.proc.stdin.write(message+"\n")
            self.proc.stdin.flush()
            response=self.responses.get(timeout=self.timeout)
            if response is None:
                raise EOFError("Worker closed stdout")
            return response
        except (OSError,EOFError,queue.Empty) as exc:
            self.poisoned=True
            raise BridgeError("C# worker communication failed/timed out; CAD may still be processing. Do not retry automatically.") from exc

    def close(self):
        if self.proc is None:
            return
        if self.proc.stdin and not self.proc.stdin.closed:
            try: self.proc.stdin.close()
            except OSError: pass
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            # Avoid interrupting an unknown in-progress CAD operation.
            print("CAD worker still running; inspect SOLIDWORKS and close the worker after operation completes.",file=sys.stderr)
        if self.proc.poll() is not None and self.proc.stdout:
            self.proc.stdout.close()

class PythonNetTransport:
    def __init__(self,assembly:Path,settings:Settings):
        self.assembly,self.settings=assembly,settings
        self.session=None
    def invoke(self,message:str)->str:
        if self.session is None:
            try:
                from pythonnet import load
                config=self.assembly.with_suffix(".runtimeconfig.json")
                load("coreclr",runtime_config=str(config))
                import clr
                clr.AddReference(str(self.assembly))
                from Kosuke.Cad import BridgeSession
                self.session=BridgeSession(str(self.settings.workspace.resolve()),self.settings.allow_write,
                                           str(self.settings.part_template) if self.settings.part_template else None,
                                           str(self.settings.assembly_template) if self.settings.assembly_template else None)
            except Exception as exc:
                raise BridgeError("Python.NET could not load the C# worker. Check .NET 10 runtime and matching architecture; stdio is also supported.") from exc
        return str(self.session.Invoke(message))
    def close(self):
        if self.session is not None:
            self.session.Dispose()
            self.session=None

class CSharpBackend:
    """Implements the same CADBackend contract as legacy pywin32 and mock."""
    def __init__(self,settings:Settings,transport=None):
        self.settings=settings
        self._transport=transport
        self._sequence=0
        self._lock=threading.RLock()
        atexit.register(self.close)

    def _connect(self):
        if sys.platform!="win32":
            raise BridgeError("The C# SOLIDWORKS backend requires native Windows. Use SWBRIDGE_BACKEND=mock here.")
        default=ROOT/"dist"/"csharp"/"SolidWorksBridge.exe"
        exe=self.settings.csharp_worker or default
        if self.settings.csharp_transport=="pythonnet":
            dll=exe if exe.suffix.lower()==".dll" else exe.with_suffix(".dll")
            if not dll.is_file() or not dll.with_suffix(".runtimeconfig.json").is_file():
                raise BridgeError("C# DLL/runtimeconfig absent. Build with scripts/build-hybrid.ps1.")
            return self._checked_transport(PythonNetTransport(dll,self.settings))
        if not exe.is_file():
            raise BridgeError("C# worker not found. Build scripts/build-hybrid.ps1 or deploy the dist/csharp folder.")
        if exe.suffix.lower() not in (".exe",".dll"):
            raise BridgeError("C# worker must be exe or dll")
        command=[str(exe)] if exe.suffix.lower()==".exe" else ["dotnet",str(exe)]
        env={**os.environ,"SWBRIDGE_WORKSPACE":str(self.settings.workspace.resolve()),
             "SWBRIDGE_ALLOW_WRITE":"1" if self.settings.allow_write else "0",
             "SWBRIDGE_PART_TEMPLATE":str(self.settings.part_template or ""),
             "SWBRIDGE_ASSEMBLY_TEMPLATE":str(self.settings.assembly_template or "")}
        return self._checked_transport(StdioTransport(command,env,timeout=self.settings.worker_timeout_sec))

    @staticmethod
    def _checked_transport(transport):
        try:
            response=json.loads(transport.invoke(json.dumps({"id":0,"method":"ping","args":{}})))
            if response.get("id")!=0 or response.get("ok") is not True or response.get("result",{}).get("protocol")!=4:
                raise BridgeError("Worker protocol mismatch (need 4): rebuild or update the entire portable package")
            return transport
        except Exception:
            transport.close()
            raise

    def _call(self,method,**args):
        with self._lock:
            if self._transport is None:
                self._transport=self._connect()
            self._sequence+=1
            request=json.dumps({"id":self._sequence,"method":method,"args":args},ensure_ascii=False,allow_nan=False)
            try:
                response=json.loads(self._transport.invoke(request))
            except (ValueError,TypeError) as exc:
                raise BridgeError("Malformed response from C# worker") from exc
            if not isinstance(response,dict) or response.get("id")!=self._sequence:
                raise BridgeError("C# response ID mismatch; inspect worker")
            if response.get("ok") is not True:
                raise BridgeError(f"C# {response.get('type','error')}: {response.get('error','unknown')}")
            result=response.get("result")
            if not isinstance(result,dict):
                raise BridgeError("Invalid C# result")
            return result
    def close(self):
        with self._lock:
            if self._transport is not None:
                self._transport.close()
                self._transport=None
    def status(self):
        return self._call("status")
    def active(self):
        return self._call("active")
    def open_model(self,path,read_only):
        return self._call("open_model",path=str(path),read_only=read_only)
    def features(self,path,limit):
        return self._call("features",path=str(path),limit=limit)
    def dimensions(self,path,limit):
        return self._call("dimensions",path=str(path),limit=limit)
    def get_dimension(self,path,name):
        return self._call("get_dimension",path=str(path),name=name)
    def configuration_names(self,path):
        return self._call("configuration_names",path=str(path))
    def switch_configuration(self,path,name):
        return self._call("switch_configuration",path=str(path),name=name)
    def components(self,path,limit,offset=0,top_level_only=False):
        return self._call("components",path=str(path),limit=limit,offset=offset,top_level_only=top_level_only)
    def mass(self,path):
        return self._call("mass",path=str(path))
    def create_profile(self,path,profile):
        return self._call("create_profile",path=str(path),profile=profile.model_dump())
    def set_dimension(self,path,name,value_si):
        return self._call("set_dimension",path=str(path),name=name,value_si=value_si)
    def rebuild(self,path):
        return self._call("rebuild",path=str(path))
    def save(self,path):
        return self._call("save",path=str(path))
    def export(self,path,target):
        return self._call("export",path=str(path),target=str(target))
    def dependencies(self,path):
        return self._call("dependencies",path=str(path))
    def copy_document(self,source,target):
        return self._call("copy_document",path=str(source),target=str(target))
    def create_assembly(self,path):
        return self._call("create_assembly",path=str(path))
    def add_components(self,path,configuration,components):
        return self._call("add_components",path=str(path),configuration=configuration,components=components)
    def move_component(self,path,configuration,name,x_mm,y_mm,z_mm):
        return self._call("move_component",path=str(path),configuration=configuration,name=name,x_mm=x_mm,y_mm=y_mm,z_mm=z_mm)
    def set_component_suppressed(self,path,configuration,name,suppressed):
        return self._call("set_component_suppressed",path=str(path),configuration=configuration,name=name,suppressed=suppressed)
    def save_assembly(self,path,configuration):
        return self._call("save_assembly",path=str(path),configuration=configuration)

    def advanced(self,method,path,configuration,**args):
        # Explicit allowlist. No arbitrary COM/macro execution.
        if method not in {"list_mate_references","list_mates","add_mate","rotate_component","replace_component",
                          "check_interference","check_collision_path","get_component_color","set_component_color","get_bom","insert_bom_table",
                          "list_motion_studies","create_motion_animation","calculate_motion_study","export_motion_video",
                          "get_part_material","set_part_material","list_part_edges","add_fillet","add_chamfer","add_loft","add_sweep",
                          "shape_metrics","list_motion_plots","export_motion_plot"}:
            raise BridgeError("Unknown advanced CAD operation")
        return self._call(method,path=str(path),configuration=configuration,**args)
