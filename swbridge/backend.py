"""Backend interface + an in-memory test double. Mock never emits CAD files."""
from pathlib import Path
from typing import Protocol
from .geometry import Profile
from .config import BridgeError

class CADBackend(Protocol):
    def status(self) -> dict: ...
    def active(self) -> dict: ...
    def open_model(self, path: Path, read_only: bool) -> dict: ...
    def features(self, path: Path, limit: int) -> dict: ...
    def dimensions(self, path: Path, limit: int) -> dict: ...
    def configuration_names(self, path: Path) -> dict: ...
    def switch_configuration(self, path: Path, name: str) -> dict: ...
    def components(self, path: Path, limit: int, offset:int=0,top_level_only:bool=False) -> dict: ...
    def mass(self, path: Path) -> dict: ...
    def create_profile(self, path: Path, profile: Profile) -> dict: ...
    def get_dimension(self, path: Path, name: str) -> dict: ...
    def set_dimension(self, path: Path, name: str, value_si: float) -> dict: ...
    def rebuild(self, path: Path) -> dict: ...
    def save(self, path: Path) -> dict: ...
    def export(self, path: Path, target: Path) -> dict: ...
    def dependencies(self,path:Path) -> dict: ...
    def copy_document(self,source:Path,target:Path) -> dict: ...
    def create_assembly(self,path:Path) -> dict: ...
    def add_components(self,path:Path,configuration:str,components:list[dict]) -> dict: ...
    def move_component(self,path:Path,configuration:str,name:str,x_mm:float,y_mm:float,z_mm:float) -> dict: ...
    def set_component_suppressed(self,path:Path,configuration:str,name:str,suppressed:bool) -> dict: ...
    def save_assembly(self,path:Path,configuration:str) -> dict: ...
    def advanced(self,method:str,path:Path,configuration:str,**args) -> dict: ...

class MockBackend:
    def __init__(self, workspace: Path):
        self.path = workspace / "demo.SLDPRT"
        self.profile = Profile(shape="rectangle", width_mm=100,height_mm=60,depth_mm=5)
        self.values = {"width@MockSketch": .1,"height@MockSketch": .06,"depth@MockExtrude": .005}
        self.parts={self.path:self.profile}
        self.assemblies={}
    def status(self):
        return {"connected": True, "backend": "mock", "simulation_only": True}
    def active(self):
        return {"title": self.path.name, "path": str(self.path), "type": "assembly" if self.path in self.assemblies else "part", "backend":"mock"}
    def check(self,path):
        if self.path != path:
            raise BridgeError("Mock active document mismatch")
    def open_model(self,path,read_only):
        raise BridgeError("Mock does not open real CAD files")
    def features(self,path,limit):
        self.check(path)
        rows = [] if path in self.assemblies else [{"name":"MockSketch","type":"ProfileFeature"},{"name":"MockExtrude","type":"Boss"}]
        return {"features":rows[:limit],"truncated":limit<len(rows)}
    def dimensions(self,path,limit):
        self.check(path)
        rows=[] if path in self.assemblies else [{"name":k,"value_si":v,"read_only":False} for k,v in self.values.items()]
        return {"dimensions":rows[:limit],"truncated":limit<len(rows)}
    def configuration_names(self,path):
        self.check(path)
        return {"names":["Default"],"active":"Default"}
    def switch_configuration(self,path,name):
        self.check(path)
        if name!="Default": raise BridgeError("Unknown mock configuration")
        return {"active":name,"rebuilt":True,"saved":False}
    def components(self,path,limit,offset=0,top_level_only=False):
        self.check(path)
        if path not in self.assemblies: raise BridgeError("Mock assembly required")
        rows=self.assemblies[path]
        return {"components":rows[offset:offset+limit],"count":len(rows),"truncated":len(rows)>offset+limit,"offset":offset,
                "configuration":"Default","simulation_only":True}
    def mass(self,path):
        self.check(path)
        if path in self.assemblies: raise BridgeError("Mock does not compute assembly mass properties")
        return {"volume_m3":self.profile.volume_mm3()*1e-9, "mass_kg":None,
                "backend":"mock", "note":"Analytic geometry only, no material or CAD"}
    def create_profile(self,path,profile):
        if path in self.parts or path in self.assemblies: raise BridgeError("Mock model already exists")
        self.path,self.profile=path,profile
        self.parts[path]=profile
        self.values={"depth@MockExtrude":profile.depth_mm/1000}
        if profile.shape=="rectangle":
            self.values.update({"width@MockSketch":profile.width_mm/1000,"height@MockSketch":profile.height_mm/1000})
        else:
            self.values["diameter@MockSketch"]=profile.diameter_mm/1000
        return {**self.active(),"saved":False,"note":"Mock creates no CAD file"}
    def get_dimension(self,path,name):
        self.check(path)
        if name not in self.values:
            raise BridgeError("Unknown mock dimension")
        return {"name":name,"value_si":self.values[name],"read_only":False}
    def set_dimension(self,path,name,value_si):
        self.check(path)
        if name not in self.values:
            raise BridgeError("Unknown mock dimension")
        field={"width@MockSketch":"width_mm","height@MockSketch":"height_mm","depth@MockExtrude":"depth_mm",
               "diameter@MockSketch":"diameter_mm"}[name]
        old=self.values[name]
        self.profile=Profile.model_validate({**self.profile.model_dump(),field:value_si*1000})
        self.values[name]=value_si
        self.parts[path]=self.profile
        return {"name":name,"previous_si":old,"value_si":value_si,"rebuilt":True,"saved":False}
    def rebuild(self,path):
        self.check(path)
        return {"rebuilt":True,"backend":"mock"}
    def save(self,path):
        self.check(path)
        raise BridgeError("Mock does not create CAD files")
    def export(self,path,target):
        self.check(path)
        raise BridgeError("Mock cannot export STEP/STL/PDF")
    def dependencies(self,path):
        if path not in self.parts and path not in self.assemblies:
            raise BridgeError("Mock does not read real CAD files")
        rows=[{"path":c["path"],"state":"simulated"} for c in self.assemblies.get(path,[])]
        return {"path":str(path),"dependencies":rows,"simulation_only":True}
    def copy_document(self,source,target):
        raise BridgeError("Mock does not copy CAD files")
    def create_assembly(self,path):
        if path in self.parts or path in self.assemblies: raise BridgeError("Mock model already exists")
        self.path=path;self.assemblies[path]=[]
        return {**self.active(),"configuration":"Default","component_count":0,"saved":False,"simulation_only":True}
    def _assembly(self,path,configuration):
        self.check(path)
        if path not in self.assemblies or configuration!="Default":
            raise BridgeError("Mock assembly/configuration mismatch")
        return self.assemblies[path]
    def add_components(self,path,configuration,components):
        rows=self._assembly(path,configuration)
        for c in components:
            source=Path(c["path"])
            if source not in self.parts:
                raise BridgeError("Mock only inserts previously simulated parts; no real files or subassemblies")
        added=[]
        for c in components:
            row={"name":f'{Path(c["path"]).stem}-{len(rows)+1}',"path":c["path"],
                 "configuration":"Default","top_level":True,"position_mm":[c["x_mm"],c["y_mm"],c["z_mm"]],
                 "fixed":not rows,"suppression_state":2,"mate_count":0,"reference_state":"simulated"}
            rows.append(row);added.append(dict(row))
        return {"path":str(path),"configuration":configuration,"added":added,"added_count":len(added),
                "rebuilt":False,"saved":False,"simulation_only":True}
    def move_component(self,path,configuration,name,x_mm,y_mm,z_mm):
        rows=self._assembly(path,configuration)
        row=next((c for c in rows if c["name"]==name),None)
        if row is None or row["fixed"] or row["suppression_state"]==0: raise BridgeError("Mock component not found, fixed or suppressed")
        old=row["position_mm"];row["position_mm"]=[x_mm,y_mm,z_mm]
        return {"name":name,"configuration":configuration,"previous_position_mm":old,"position_mm":row["position_mm"],
                "rebuilt":False,"saved":False,"simulation_only":True}
    def set_component_suppressed(self,path,configuration,name,suppressed):
        row=next((c for c in self._assembly(path,configuration) if c["name"]==name),None)
        if row is None: raise BridgeError("Mock component not found")
        row["suppression_state"]=0 if suppressed else 2
        return {"name":name,"configuration":configuration,"suppressed":suppressed,"saved":False,"simulation_only":True}
    def save_assembly(self,path,configuration):
        self._assembly(path,configuration)
        raise BridgeError("Mock does not save real assemblies")
