import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pydantic import ValidationError
from swbridge.config import Settings, BridgeError
from swbridge.csharp_backend import CSharpBackend
from swbridge.service import Service
from swbridge.assembly import ComponentPlacement

class Recorder:
    """Wire-protocol test only: no real SOLIDWORKS or .NET."""
    def __init__(self): self.requests=[]
    def invoke(self,raw):
        req=json.loads(raw); self.requests.append(req)
        return json.dumps({"id":req["id"],"ok":True,"result":{"test_double":True}})
    def close(self): pass

class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        (self.root/"existing.SLDASM").write_text("fixture")
        (self.root/"part.SLDPRT").write_text("fixture")
        (self.root/"sub.SLDASM").write_text("fixture")
        self.transport=Recorder()
        self.settings=Settings(self.root,allow_write=True)
        self.svc=Service(self.settings,CSharpBackend(self.settings,self.transport))
        self.addCleanup(self.svc.close)
    def test_settings_template(self):
        with patch.dict(os.environ,{"SWBRIDGE_ASSEMBLY_TEMPLATE":str(self.root/"blank.asmdot")}):
            self.assertEqual(Settings.from_env().assembly_template,self.root/"blank.asmdot")
    def test_file_discovery_and_limit(self):
        sub=self.root/"project";sub.mkdir()
        (sub/"nested.sldprt").touch()
        (self.root/"noise.txt").touch()
        top=self.svc.list_cad_files()
        self.assertEqual({row["path"] for row in top["files"]},{"existing.SLDASM","part.SLDPRT","sub.SLDASM"})
        deep=self.svc.list_cad_files(recursive=True)
        self.assertIn("project/nested.sldprt",[row["path"] for row in deep["files"]])
        self.assertTrue(self.svc.list_cad_files(limit=1)["truncated"])
        self.assertEqual(self.svc.list_cad_files("project")["files"][0]["type"],"part")
        with self.assertRaises(BridgeError):self.svc.list_cad_files("..")
        self.assertEqual(self.transport.requests,[])
    def test_file_discovery_no_symlink(self):
        with tempfile.TemporaryDirectory() as outside:
            (Path(outside)/"secret.sldprt").touch()
            try: (self.root/"escape").symlink_to(outside,target_is_directory=True)
            except OSError: self.skipTest("symlink unavailable")
            self.assertFalse(any("secret" in row["path"] for row in self.svc.list_cad_files(recursive=True)["files"]))
            with self.assertRaises(BridgeError):self.svc.list_cad_files("escape")
    def test_read_only_guards(self):
        s=Settings(self.root,allow_write=False)
        service=Service(s,CSharpBackend(s,self.transport));self.addCleanup(service.close)
        for fn,args in [
            (service.open_document,("existing.SLDASM",False)),
            (service.copy_document,("part.SLDPRT","copy.SLDPRT")),
            (service.create_assembly,("new.SLDASM",)),
            (service.add_components,("existing.SLDASM","Default",[{"path":"part.SLDPRT"}])),
            (service.move_component,("existing.SLDASM","Default","part-1",1,2,3)),
            (service.set_component_suppressed,("existing.SLDASM","Default","part-1",True)),
            (service.save_assembly,("existing.SLDASM","Default")),
            (service.switch_configuration,("existing.SLDASM","Default")),
            (service.rebuild,("existing.SLDASM",))]:
            with self.assertRaises(BridgeError):fn(*args)
        self.assertEqual(self.transport.requests,[])
        service.open_document("existing.SLDASM");service.document_dependencies("existing.SLDASM")
        self.assertTrue(self.transport.requests[0]["args"]["read_only"])
        self.assertEqual(self.transport.requests[1]["method"],"dependencies")
    def test_copy_constraints(self):
        for target in ["../copy.SLDPRT","existing.SLDASM","part.SLDPRT","other/copy.SLDPRT"]:
            with self.assertRaises(BridgeError):self.svc.copy_document("part.SLDPRT",target)
        self.svc.copy_document("existing.SLDASM","copy.SLDASM")
        self.assertEqual(self.transport.requests[0]["method"],"copy_document")
        self.assertEqual(self.transport.requests[0]["args"]["target"],str(self.root/"copy.SLDASM"))
    def test_assembly_creation_constraints(self):
        for path in ["existing.SLDASM","part2.sldprt","../new.sldasm"]:
            with self.assertRaises(BridgeError):self.svc.create_assembly(path)
        self.svc.create_assembly("new.SLDASM")
        self.assertEqual(self.transport.requests[-1]["args"]["path"],str(self.root/"new.SLDASM"))
    def test_insert_input_preflight(self):
        for bad in ("existing.SLDASM","missing.SLDPRT","../escape.SLDPRT","drawing.SLDDRW"):
            with self.assertRaises(BridgeError):self.svc.add_components("existing.SLDASM","Default",[{"path":bad}])
        with self.assertRaises(ValidationError):self.svc.add_components("existing.SLDASM","Default",[])
        with self.assertRaises(ValidationError):self.svc.add_components("existing.SLDASM","Default",[{"path":"part.SLDPRT","x_mm":float("nan")}])
        with self.assertRaises(ValidationError):self.svc.add_components("existing.SLDASM","Default",[{"path":"part.SLDPRT","z_mm":1e7}])
        with self.assertRaises(ValidationError):self.svc.add_components("existing.SLDASM","Default",[{"path":"part.SLDPRT"}]*51)
        self.assertEqual(self.transport.requests,[])
    def test_wire_operations(self):
        self.svc.open_document("existing.SLDASM",False)
        self.svc.add_components("existing.SLDASM","CfgA",[
            {"path":"part.SLDPRT","x_mm":120}, {"path":"part.SLDPRT","z_mm":30}, {"path":"sub.SLDASM"}])
        self.svc.list_components("existing.SLDASM",limit=10,offset=20,top_level_only=True)
        self.svc.move_component("existing.SLDASM","CfgA","part-2",12,34,56)
        self.svc.set_component_suppressed("existing.SLDASM","CfgA","part-2",True)
        self.svc.save_assembly("existing.SLDASM","CfgA")
        self.svc.switch_configuration("existing.SLDASM","CfgB")
        self.svc.rebuild("existing.SLDASM")
        r=self.transport.requests
        self.assertEqual([x["method"] for x in r],["open_model","add_components","components","move_component","set_component_suppressed","save_assembly","switch_configuration","rebuild"])
        self.assertFalse(r[0]["args"]["read_only"])
        self.assertEqual(r[1]["args"]["configuration"],"CfgA")
        self.assertEqual(r[1]["args"]["components"][0]["path"],str(self.root/"part.SLDPRT"))
        self.assertEqual(r[1]["args"]["components"][0]["x_mm"],120)
        self.assertEqual(r[1]["args"]["components"][1]["path"],r[1]["args"]["components"][0]["path"])
        self.assertEqual(r[2]["args"]["offset"],20)
        self.assertTrue(r[2]["args"]["top_level_only"])
        self.assertEqual(r[3]["args"]["name"],"part-2")
        self.assertTrue(r[4]["args"]["suppressed"])
    def test_legacy_assembly_write_not_advertised_as_supported(self):
        s=Service(Settings(self.root,allow_write=True,cad_engine="python"))
        with self.assertRaises(BridgeError):s.create_assembly("new.SLDASM")
        with self.assertRaises(BridgeError):s.open_document("existing.SLDASM",False)
    def test_mock_workflow(self):
        s=Service(Settings(self.root,"mock",True))
        s.create_profile("sample.SLDPRT",{"shape":"rectangle","width_mm":10,"height_mm":20,"depth_mm":5})
        created=s.create_assembly("sample.SLDASM")
        self.assertFalse(created["saved"])
        self.assertEqual(s.active_document()["type"],"assembly")
        r=s.add_components("sample.SLDASM","Default",[
            {"path":"sample.SLDPRT"}, {"path":"sample.SLDPRT","x_mm":25}])
        self.assertTrue(r["simulation_only"]);self.assertEqual(r["added_count"],2)
        with self.assertRaises(BridgeError):s.move_component("sample.SLDASM","Default","sample-1",2,3,4)
        with self.assertRaises(BridgeError):s.move_component("sample.SLDASM","wrong","sample-2",2,3,4)
        s.move_component("sample.SLDASM","Default","sample-2",50,0,0)
        s.set_component_suppressed("sample.SLDASM","Default","sample-2",True)
        row=s.list_components("sample.SLDASM",limit=1,offset=1)["components"][0]
        self.assertEqual(row["position_mm"],[50,0,0])
        self.assertEqual(row["suppression_state"],0)
        with self.assertRaises(BridgeError):s.save_assembly("sample.SLDASM","Default")
        self.assertFalse((self.root/"sample.SLDASM").exists())
        self.assertFalse((self.root/"sample.SLDPRT").exists())

if __name__=="__main__":unittest.main()
