import csv
import json
import os
import shutil
import subprocess
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from pydantic import ValidationError
from swbridge.config import Settings, BridgeError
from swbridge.service import Service
from swbridge.csharp_backend import CSharpBackend
from swbridge.engineering import MaterialSpec, BoundarySpec, compare_metrics
from swbridge.portable import configure
from swbridge.cli import invoke

METRICS={"mass_kg":1.0,"volume_m3":0.001,"surface_area_m2":.05,"body_count":1,"face_count":6,"edge_count":12,
         "bounding_box_mm":[0,0,0,100,100,100],"features":[{"name":"Boss","type":"Boss"}]}
MAT={"name":"Practice material","domains":[1],"density_kg_m3":7800,"conductivity_w_m_k":45,
     "heat_capacity_j_kg_k":480,"young_modulus_pa":2e11,"poisson_ratio":.3}

class Wire:
    def __init__(self):self.requests=[];self.metrics=dict(METRICS)
    def invoke(self,raw):
        req=json.loads(raw);self.requests.append(req)
        result=self.metrics if req["method"]=="shape_metrics" else {"wire_only":True}
        return json.dumps({"id":req["id"],"ok":True,"result":result})
    def close(self):pass

class EngineeringTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        for name in ("practice.SLDPRT","assembly.SLDASM","part.step"):
            (self.root/name).write_text("synthetic test placeholder")
        (self.root/"mat.sldmat").write_text('<materials><material name="Steel"><physicalproperties><DENS value="7800" units="kg/m3"/></physicalproperties></material></materials>')
        self.wire=Wire()
        self.settings=Settings(self.root,allow_write=True)
        self.svc=Service(self.settings,CSharpBackend(self.settings,self.wire))
        self.addCleanup(self.svc.close)
        self.args={"expected_document":"practice.SLDPRT","expected_configuration":"Default"}
    def test_routes(self):
        operations={
            "get_part_material":{},"set_part_material":{"database":"mat.sldmat","material":"Steel"},
            "list_part_edges":{"selected_only":True},"add_fillet":{"edge_ids":["AbCd"],"radius_mm":1},
            "add_chamfer":{"edge_ids":["AbCd"],"distance_mm":2},"add_loft":{"profiles":["A","B"]},
            "add_sweep":{"profile":"A","sweep_path":"C"},
        }
        for name,args in operations.items():self.assertEqual(invoke(self.svc,name,{**self.args,**args}),{"wire_only":True})
        self.assertEqual([r["method"] for r in self.wire.requests],list(operations))
        self.assertEqual(self.wire.requests[1]["args"]["database"],str(self.root/"mat.sldmat"))
        self.assertEqual(self.wire.requests[3]["args"]["size_mm"],1)
        self.svc.list_motion_plots("assembly.SLDASM","Default","Motion")
        self.svc.export_motion_plot("assembly.SLDASM","Default","Motion","Plot","plot.csv")
        self.assertEqual(self.wire.requests[-1]["args"]["target"],str(self.root/"plot.csv"))
    def test_material_local_parse(self):
        r=self.svc.list_materials("mat.sldmat")
        self.assertEqual(r["materials"][0]["name"],"Steel")
        self.assertEqual(r["materials"][0]["properties_raw"]["DENS"]["value"],"7800")
        (self.root/"evil.sldmat").write_text('<!DOCTYPE foo [<!ENTITY x "x">]><root/>')
        with self.assertRaises(BridgeError):self.svc.list_materials("evil.sldmat")
        with self.assertRaises(BridgeError):self.svc.list_materials("../outside.sldmat")
    def test_material_and_feature_validation(self):
        invalid=[("add_fillet",{"edge_ids":[],"radius_mm":1}),("add_chamfer",{"edge_ids":["same","same"],"distance_mm":1}),
                 ("add_sweep",{"profile":"A","sweep_path":"A"}),("add_loft",{"profiles":["A"]}),
                 ("set_part_material",{"database":"practice.SLDPRT","material":"x"})]
        for name,args in invalid:
            with self.subTest(name=name),self.assertRaises((BridgeError,ValidationError)):invoke(self.svc,name,{**self.args,**args})
        self.assertEqual(self.wire.requests,[])
    def test_write_guard(self):
        svc=Service(Settings(self.root,allow_write=False),CSharpBackend(Settings(self.root),self.wire))
        self.addCleanup(svc.close)
        with self.assertRaises(BridgeError):svc.add_fillet("practice.SLDPRT","Default",["id"],1)
        with self.assertRaises(BridgeError):svc.shape_snapshot("practice.SLDPRT","Default","snap.json")
        self.assertEqual(self.wire.requests,[])
    def test_shapes(self):
        self.svc.shape_snapshot("practice.SLDPRT","Default","before.json")
        self.wire.metrics={**METRICS,"volume_m3":.0005,"face_count":7,"features":METRICS["features"]+[{"name":"Fillet","type":"Fillet"}]}
        self.svc.shape_snapshot("practice.SLDPRT","Default","after.json")
        comp=self.svc.compare_shapes("before.json","after.json")
        self.assertAlmostEqual(comp["metrics"]["volume_m3"]["percent"],-50)
        self.assertEqual(comp["features_added"],[("Fillet","Fillet")])
        with self.assertRaises(BridgeError):self.svc.shape_snapshot("practice.SLDPRT","Default","before.json")
    def test_comsol_generation_and_mapping(self):
        bc=[{"kind":"temperature","boundaries":[2],"temperature_k":300},{"kind":"fixed","boundaries":[1]}]
        with self.assertRaises(BridgeError):self.svc.prepare_comsol_handoff("part.step","case",[MAT],bc)
        self.assertFalse((self.root/"case").exists())
        r=self.svc.prepare_comsol_handoff("part.step","case",[MAT],bc,True)
        data=json.loads(Path(r["manifest"]).read_text())
        source=Path(r["java"]).read_text()
        self.assertTrue(data["mapping_confirmed_by_user"])
        for token in ("HeatTransfer","SolidMechanics","TemperatureBoundary",'set("T0"',"Enu","importData()","new int[]{2}"):
            self.assertIn(token,source)
        self.assertNotIn(".study()",source);self.assertNotIn(".sol()",source)
        with self.assertRaises(BridgeError):self.svc.prepare_comsol_handoff("part.step","case",[MAT],bc,True)
        with self.assertRaises(BridgeError):self.svc.prepare_comsol_handoff("part.step","case2",[MAT,{**MAT,"name":"Other"}],bc,True)
        self.assertFalse((self.root/"case2").exists())
    def test_invalid_comsol_parameters(self):
        with self.assertRaises(ValidationError):MaterialSpec(**{**MAT,"poisson_ratio":.5})
        with self.assertRaises(ValidationError):BoundarySpec(kind="fixed",boundaries=[1],temperature_k=300)
    def test_graph_real_file_and_escape(self):
        f=self.root/"plot.csv";f.write_text("time,force\n0,3\n1,5\n2,4\n")
        r=self.svc.plot_motion_csv("plot.csv","plot.svg",x_label="Time & s",y_label="Force <N>")
        self.assertEqual(r["points"],3)
        svg=ET.parse(self.root/"plot.svg")
        self.assertIn("Time & s",(self.root/"plot.svg").read_text().replace("&amp;","&"))
        self.assertIsNotNone(svg.getroot().find(".//{http://www.w3.org/2000/svg}polyline"))
        with self.assertRaises(BridgeError):self.svc.plot_motion_csv("plot.csv","plot.svg")
    @unittest.skipUnless(shutil.which("ffmpeg"),"Local FFmpeg not installed")
    def test_actual_mp4_conversion(self):
        ffmpeg=Path(shutil.which("ffmpeg"))
        src=self.root/"synthetic.avi"
        subprocess.run([str(ffmpeg),"-nostdin","-loglevel","error","-f","lavfi","-i","color=c=blue:s=160x120:r=10",
                        "-t","0.4","-c:v","mpeg4",str(src)],check=True,timeout=30)
        svc=Service(Settings(self.root,allow_write=True,ffmpeg_exe=ffmpeg))
        self.addCleanup(svc.close)
        r=svc.convert_motion_mp4("synthetic.avi","out.mp4",30)
        self.assertTrue(r["decode_verified"])
        self.assertTrue(src.exists())
        with self.assertRaises(BridgeError):svc.convert_motion_mp4("synthetic.avi","out.mp4",30)
    def test_config_preserves_other_sections(self):
        conf=self.root/"config.toml"
        content='model = "example"\n# keep this\n[mcp_servers.other]\ncommand = "other"\n[mcp_servers.solidworks]\ncommand = "old"\n[mcp_servers.solidworks.env]\nOLD = "old"\n[profiles.dev]\nmodel = "example"\n'
        conf.write_text(content)
        worker=self.root/"SolidWorksBridge.exe";worker.touch()
        launcher=self.root/"swbridge.exe";launcher.touch()
        backup=configure(conf,launcher,["mcp"],self.root,worker,allow_write=True)
        self.assertEqual(backup.read_text(),content)
        new=tomllib.loads(conf.read_text())
        self.assertEqual(new["mcp_servers"]["other"]["command"],"other")
        self.assertEqual(new["profiles"]["dev"]["model"],"example")
        self.assertEqual(new["mcp_servers"]["solidworks"]["env"]["SWBRIDGE_ALLOW_WRITE"],"1")
        self.assertNotIn("OLD",new["mcp_servers"]["solidworks"]["env"])
        self.assertIn("# keep this",conf.read_text())
    def test_config_uncommon_representation_is_rejected_without_change(self):
        conf=self.root/"config.toml";conf.write_text('mcp_servers = { solidworks = { command = "old" } }\n')
        worker=self.root/"SolidWorksBridge.exe";worker.touch()
        launcher=self.root/"swbridge.exe";launcher.touch()
        before=conf.read_bytes()
        with self.assertRaises((BridgeError,tomllib.TOMLDecodeError)):configure(conf,launcher,["mcp"],self.root,worker)
        self.assertEqual(conf.read_bytes(),before)
    def test_protocol_rejects_old_worker(self):
        class Old(Wire):
            def invoke(self,raw):return '{"id":0,"ok":true,"result":{"protocol":3}}'
        with self.assertRaises(BridgeError):CSharpBackend._checked_transport(Old())

class OptimizerTests(unittest.TestCase):
    def test_restore_and_rank(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"practice.SLDPRT").touch()
            class Fake:
                def __init__(self):self.values={"w":.03,"d":.02}
                def configuration_names(self,p):return {"active":"Default"}
                def get_dimension(self,p,n):return {"value_si":self.values[n],"read_only":False}
                def set_dimension(self,p,n,v):self.values[n]=v;return {"value_si":v}
                def advanced(self,method,p,c,**args):
                    if method=="get_part_material":return {"assigned":True}
                    vol=self.values["w"]*self.values["d"]*.01
                    return {**METRICS,"volume_m3":vol,"mass_kg":vol*7800}
            fake=Fake();svc=Service(Settings(root,allow_write=True),fake)
            out=svc.optimize_dimensions("practice.SLDPRT","Default",[{"name":"w","values":[10,20],"unit":"mm"},{"name":"d","values":[10,20],"unit":"mm"}],"min_mass","design.csv")
            self.assertEqual(out["cases"],4);self.assertTrue(out["original_restored"])
            self.assertAlmostEqual(out["best"]["volume_m3"],1e-6)
            self.assertEqual(fake.values,{"w":.03,"d":.02})
            with (root/"design.csv").open(encoding="utf-8-sig") as stream:
                self.assertEqual(len(list(csv.DictReader(stream))),4)
if __name__=="__main__":unittest.main()
