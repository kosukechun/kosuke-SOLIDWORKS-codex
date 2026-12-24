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
    def components(self, path: Path, limit: int) -> dict: ...
    def mass(self, path: Path) -> dict: ...
    def create_profile(self, path: Path, profile: Profile) -> dict: ...
    def get_dimension(self, path: Path, name: str) -> dict: ...
    def set_dimension(self, path: Path, name: str, value_si: float) -> dict: ...
    def rebuild(self, path: Path) -> dict: ...
    def save(self, path: Path) -> dict: ...
    def export(self, path: Path, target: Path) -> dict: ...

class MockBackend:
    def __init__(self, workspace: Path):
        self.path = workspace / "demo.SLDPRT"
        self.profile = Profile(shape="rectangle", width_mm=100,height_mm=60,depth_mm=5)
        self.values = {"width@MockSketch": .1,"height@MockSketch": .06,"depth@MockExtrude": .005}
    def status(self):
        return {"connected": True, "backend": "mock", "simulation_only": True}
    def active(self):
        return {"title": self.path.name, "path": str(self.path), "type": "part", "backend":"mock"}
    def check(self,path):
        if self.path != path:
            raise BridgeError("Mock active document mismatch")
    def open_model(self,path,read_only):
        raise BridgeError("Mock does not open real CAD files")
    def features(self,path,limit):
        self.check(path)
        rows = [{"name":"MockSketch","type":"ProfileFeature"},{"name":"MockExtrude","type":"Boss"}]
        return {"features":rows[:limit],"truncated":limit<len(rows)}
    def dimensions(self,path,limit):
        self.check(path)
        rows=[{"name":k,"value_si":v,"read_only":False} for k,v in self.values.items()]
        return {"dimensions":rows[:limit],"truncated":limit<len(rows)}
    def configuration_names(self,path):
        self.check(path)
        return {"names":["Default"],"active":"Default"}
    def switch_configuration(self,path,name):
        self.check(path)
        if name!="Default": raise BridgeError("Unknown mock configuration")
        return {"active":name,"rebuilt":True,"saved":False}
    def components(self,path,limit):
        self.check(path)
        raise BridgeError("Mock is a part, not an assembly")
    def mass(self,path):
        self.check(path)
        return {"volume_m3":self.profile.volume_mm3()*1e-9, "mass_kg":None,
                "backend":"mock", "note":"Analytic geometry only, no material or CAD"}
    def create_profile(self,path,profile):
        self.path,self.profile=path,profile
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
