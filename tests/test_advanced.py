"""Test validation, all new wire routes and output safety without fabricating COM success."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from pydantic import ValidationError
from swbridge.config import Settings,BridgeError
from swbridge.service import Service,TOOLS
from swbridge.csharp_backend import CSharpBackend
from swbridge.cli import invoke

class Wire:
    def __init__(self):
        self.requests=[]
        self.bom=None
        self.fail=False
    def invoke(self,raw):
        req=json.loads(raw);self.requests.append(req)
        if self.fail:return json.dumps({"id":req["id"],"ok":False,"error":"API failure","type":"TestError"})
        result=self.bom if req["method"]=="get_bom" and self.bom is not None else {"wire_only":True}
        return json.dumps({"id":req["id"],"ok":True,"result":result})
    def close(self):pass

class AdvancedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        for name in ("unit.SLDASM","plate.SLDPRT","new_plate.SLDPRT","bom.sldbomtbt"):
            (self.root/name).write_text("synthetic test placeholder")
        self.wire=Wire()
        self.settings=Settings(self.root,allow_write=True)
        self.svc=Service(self.settings,CSharpBackend(self.settings,self.wire))
        self.addCleanup(self.svc.close)
        self.args={"expected_document":"unit.SLDASM","expected_configuration":"Practice"}
        self.first={"component_name":"plate-1","kind":"plane","reference":"Front Plane"}
        self.second={"component_name":"plate-2","kind":"face","reference":"YWJj"}
    def run_tool(self,tool,**kwargs):
        return invoke(self.svc,tool,{**self.args,**kwargs})
    def test_all_advanced_wire_operations(self):
        commands={
            "list_mate_references":{"component_name":"plate-1","include_faces":True},
            "list_mates":{},
            "add_mate":{"first":self.first,"second":self.second,"mate_type":"distance","distance_mm":12.5},
            "rotate_component":{"component_name":"plate-2","axis":"z","angle_deg":-90},
            "replace_component":{"component_name":"plate-2","replacement_path":"new_plate.SLDPRT","replacement_configuration":"New","reattach_mates":True},
            "check_interference":{"include_touching":True},
            "check_collision_path":{"component_name":"plate-2","x_mm":100,"y_mm":0,"z_mm":0,"samples":21},
            "get_component_color":{"component_name":"plate-2"},
            "set_component_color":{"component_name":"plate-2","color":"#336699","transparency":0.5},
            "get_bom":{"scope":"top_level"},
            "insert_bom_table":{"bom_template":"bom.sldbomtbt","scope":"indented"},
            "list_motion_studies":{},
            "create_motion_animation":{"study_name":"Rotation","animation":"turntable","axis":"z","duration_sec":10,"rotations":2},
            "calculate_motion_study":{"study_name":"Rotation"},
            "export_motion_video":{"study_name":"Rotation","output":"video.avi","fps":24}
        }
        for name,args in commands.items():
            self.assertIn(name,TOOLS)
            self.assertEqual(self.run_tool(name,**args),{"wire_only":True})
        self.assertEqual([r["method"] for r in self.wire.requests],list(commands))
        for r in self.wire.requests:
            self.assertEqual(r["args"]["path"],str(self.root/"unit.SLDASM"))
            self.assertEqual(r["args"]["configuration"],"Practice")
        self.assertEqual(self.wire.requests[2]["args"]["distance_mm"],12.5)
        self.assertEqual(self.wire.requests[2]["args"]["second"],self.second)
        self.assertEqual(self.wire.requests[4]["args"]["target"],str(self.root/"new_plate.SLDPRT"))
        self.assertEqual(self.wire.requests[10]["args"]["template"],str(self.root/"bom.sldbomtbt"))
        self.assertEqual(self.wire.requests[-1]["args"]["target"],str(self.root/"video.avi"))
        self.assertFalse((self.root/"video.avi").exists()) # Test worker didn't render a video.
    def test_read_only_rejects_all_writes(self):
        settings=Settings(self.root,allow_write=False)
        svc=Service(settings,CSharpBackend(settings,self.wire))
        self.addCleanup(svc.close)
        writes={
            "add_mate":{"first":self.first,"second":self.second,"mate_type":"coincident"},
            "rotate_component":{"component_name":"plate-2","axis":"x","angle_deg":90},
            "replace_component":{"component_name":"plate-2","replacement_path":"new_plate.SLDPRT","replacement_configuration":"Default"},
            "set_component_color":{"component_name":"plate-2","color":"#FF0000"},
            "export_bom_csv":{"output":"bom.csv"},
            "insert_bom_table":{"bom_template":"bom.sldbomtbt"},
            "create_motion_animation":{"study_name":"new"},
            "calculate_motion_study":{"study_name":"old"},
            "export_motion_video":{"study_name":"old","output":"v.avi"},
        }
        for tool,args in writes.items():
            with self.subTest(tool=tool),self.assertRaises(BridgeError):
                invoke(svc,tool,{**self.args,**args})
        self.assertEqual(self.wire.requests,[])
        invoke(svc,"check_interference",self.args)
        self.assertEqual(self.wire.requests[-1]["method"],"check_interference")
    def test_bad_inputs_never_reach_worker(self):
        bad=[
            ("add_mate",{"first":self.first,"second":self.first,"mate_type":"coincident"}),
            ("add_mate",{"first":self.first,"second":self.second,"mate_type":"coincident","distance_mm":1}),
            ("add_mate",{"first":self.first,"second":self.second,"mate_type":"angle","angle_deg":181}),
            ("add_mate",{"first":self.first,"second":self.second,"mate_type":"parallel","lock_rotation":True}),
            ("rotate_component",{"component_name":"plate-2","axis":"bad","angle_deg":90}),
            ("rotate_component",{"component_name":"plate-2","axis":"x","angle_deg":float("nan")}),
            ("set_component_color",{"component_name":"plate-2","color":"red"}),
            ("set_component_color",{"component_name":"plate-2","color":"#FF0000","transparency":1.1}),
            ("check_collision_path",{"component_name":"plate-2","x_mm":100,"y_mm":0,"z_mm":0,"samples":101}),
            ("replace_component",{"component_name":"plate-2","replacement_path":"../escape.SLDPRT","replacement_configuration":"Default"}),
            ("insert_bom_table",{"bom_template":"plate.SLDPRT"}),
            ("create_motion_animation",{"study_name":"new","duration_sec":0}),
            ("export_motion_video",{"study_name":"old","output":"v.mp4"}),
            ("export_motion_video",{"study_name":"old","output":"v.avi","fps":61}),
        ]
        for tool,args in bad:
            with self.subTest(tool=tool,args=args),self.assertRaises((BridgeError,ValidationError)):
                self.run_tool(tool,**args)
        self.assertEqual(self.wire.requests,[])
    def test_output_and_document_paths(self):
        (self.root/"existing.avi").write_bytes(b"existing")
        for output in ("existing.avi","../escaped.avi","x.mp4"):
            with self.assertRaises(BridgeError):self.run_tool("export_motion_video",study_name="old",output=output)
        for path in ("../unit.SLDASM","plate.SLDPRT","missing.SLDASM"):
            with self.assertRaises(BridgeError):self.svc.check_interference(path,"Practice")
        with self.assertRaises(BridgeError):self.svc.check_interference("unit.SLDASM","")
        self.assertEqual(self.wire.requests,[])
        self.assertEqual((self.root/"existing.avi").read_bytes(),b"existing")
    def make_bom(self):
        return {"rows":[{"file_name":"plate.SLDPRT","path":str(self.root/"plate.SLDPRT"),"configuration":"=SUM(1,1)","quantity":2}],
                "distinct_rows":1,"total_quantity":2}
    def test_bom_csv_real_output_and_formula_escaping(self):
        self.wire.bom=self.make_bom()
        r=self.run_tool("export_bom_csv",output="bom.csv")
        self.assertEqual(r["total_quantity"],2)
        path=self.root/"bom.csv"
        self.assertEqual(path.read_bytes()[:3],b"\xef\xbb\xbf")
        with path.open(encoding="utf-8-sig",newline="") as f:
            data=list(csv.DictReader(f))
        self.assertEqual(data[0]["configuration"],"'=SUM(1,1)")
        self.assertEqual(data[0]["quantity"],"2")
        original=path.read_bytes()
        with self.assertRaises(BridgeError):self.run_tool("export_bom_csv",output="bom.csv")
        self.assertEqual(path.read_bytes(),original)
    def test_bom_rejects_invalid_data(self):
        for mutation in ("mismatch","foreign","negative","missing"):
            self.wire.bom=self.make_bom()
            if mutation=="mismatch":self.wire.bom["total_quantity"]=3
            elif mutation=="foreign":self.wire.bom["rows"][0]["path"]=str(self.root.parent/"foreign.SLDPRT")
            elif mutation=="negative":self.wire.bom["rows"][0]["quantity"]=-1
            else:self.wire.bom["rows"][0].pop("path")
            with self.subTest(mutation=mutation),self.assertRaises(BridgeError):self.run_tool("export_bom_csv",output="bad.csv")
            self.assertFalse((self.root/"bad.csv").exists())
    def test_mock_and_legacy_do_not_fake_success(self):
        for settings in (Settings(self.root,backend="mock",allow_write=True),Settings(self.root,allow_write=True,cad_engine="python")):
            with self.assertRaises(BridgeError):Service(settings).check_interference("unit.SLDASM","Practice")
            with self.assertRaises(BridgeError):Service(settings).export_motion_video("unit.SLDASM","Practice","old","out.avi")
        self.assertFalse((self.root/"out.avi").exists())
    def test_worker_error_propagated_not_retried(self):
        self.wire.fail=True
        with self.assertRaisesRegex(BridgeError,"API failure"):self.run_tool("calculate_motion_study",study_name="old")
        self.assertEqual(len(self.wire.requests),1)
    def test_allowlist(self):
        with self.assertRaises(BridgeError):self.svc.cad.advanced("arbitrary_macro",self.root/"unit.SLDASM","Practice")
        self.assertEqual(self.wire.requests,[])

if __name__=="__main__":unittest.main()
