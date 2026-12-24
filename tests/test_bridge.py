import csv
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pydantic import ValidationError
from swbridge.config import Settings, BridgeError
from swbridge.geometry import Profile, flange_profile
from swbridge.service import Service, TOOLS
from swbridge.analysis import grid,make_case,run_comsol

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.settings=Settings(self.root,"mock",True)
        self.svc=Service(self.settings)
    def tearDown(self):
        self.tmp.cleanup()
    def test_traversal(self):
        for filename in ("../outside.step",str(self.root.parent/"outside.step"),"a:stream.step"):
            with self.assertRaises(BridgeError):
                self.settings.path(filename)
    def test_symlink(self):
        try:
            (self.root/"escape").symlink_to(self.root.parent,target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        with self.assertRaises(BridgeError):
            self.settings.path("escape/out.csv")
    def test_no_overwrite(self):
        (self.root/"a.step").write_text("sentinel")
        with self.assertRaises(BridgeError):
            self.settings.path("a.step",new=True)
    def test_read_only(self):
        s=Service(Settings(self.root,"mock"))
        for fn,args in [(s.set_dimension,("demo.SLDPRT","depth@MockExtrude",5,"mm")),
                        (s.export_model,("demo.SLDPRT","test.step")),
                        (s.save_part,("demo.SLDPRT",)),
                        (s.rebuild,("demo.SLDPRT",))]:
            with self.assertRaises(BridgeError):
                fn(*args)
    def test_preview(self):
        p=Profile(shape="rectangle",width_mm=100,height_mm=60,depth_mm=5,
                  holes=[{"x_mm":0,"y_mm":0,"diameter_mm":6}])
        self.assertAlmostEqual(self.svc.preview_profile(p)["volume_mm3"],(6000-9*math.pi)*5)
    def test_bad_geometry(self):
        with self.assertRaises(ValidationError):
            Profile(shape="rectangle",width_mm=100,height_mm=60,depth_mm=5,
                    holes=[{"x_mm":50,"y_mm":0,"diameter_mm":6}])
        with self.assertRaises(ValidationError):
            Profile(shape="circle",diameter_mm=100,depth_mm=5,
                    holes=[{"x_mm":0,"y_mm":0,"diameter_mm":6},{"x_mm":3,"y_mm":0,"diameter_mm":6}])
        with self.assertRaises(ValidationError):
            Profile(shape="circle",diameter_mm=float("inf"),depth_mm=5)
    def test_flange(self):
        p=flange_profile(100,40,10,75,8,6)
        self.assertAlmostEqual(p.volume_mm3(),(2500-400-6*16)*math.pi*10)
        self.svc.create_flange("flange.SLDPRT",100,40,10,75,8,6)
        self.assertFalse((self.root/"flange.SLDPRT").exists())
        self.assertAlmostEqual(self.svc.mass_properties("flange.SLDPRT")["volume_m3"],p.volume_mm3()*1e-9)
        with self.assertRaises(BridgeError):
            self.svc.export_model("flange.SLDPRT","flange.step")
    def test_active_mismatch(self):
        with self.assertRaises(BridgeError):
            self.svc.mass_properties("other.SLDPRT")
    def test_dimension(self):
        result=self.svc.set_dimension("demo.SLDPRT","depth@MockExtrude",10,"mm")
        self.assertAlmostEqual(result["value_si"],.01)
        self.assertFalse(result["saved"])
        self.assertAlmostEqual(self.svc.mass_properties("demo.SLDPRT")["volume_m3"],.00006)
    def test_sweep(self):
        result=self.svc.sweep_dimension("demo.SLDPRT","depth@MockExtrude",[2,3,4],"mm","out.csv")
        self.assertTrue(result["original_restored"])
        self.assertAlmostEqual(self.svc.get_dimension("demo.SLDPRT","depth@MockExtrude")["value_si"],.005)
        with (self.root/"out.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(len(list(csv.DictReader(f))),3)
    def test_failed_sweep_restores(self):
        with self.assertRaises(ValidationError):
            self.svc.sweep_dimension("demo.SLDPRT","depth@MockExtrude",[2,-3],"mm","partial.csv")
        self.assertAlmostEqual(self.svc.get_dimension("demo.SLDPRT","depth@MockExtrude")["value_si"],.005)
        self.assertTrue((self.root/"partial.csv").exists())
    def test_grid(self):
        self.assertEqual(len(grid({"x":[1,2],"y":[3,4]})),4)
        with self.assertRaises(BridgeError):
            grid({"x":[1,2],"y":[3,4]},3)
    def test_case(self):
        (self.root/"test.step").write_text("test fixture only")
        r=make_case(self.settings,"test.step","case.json",{"width":10},{"width":"mm"},"test")
        self.assertEqual(r["solver_status"],"not_run")
        self.assertEqual(len(r["geometry_sha256"]),64)
        self.assertEqual(json.loads((self.root/"case.json").read_text())["parameters"],{"width":10})
    def test_comsol_runner(self):
        exe=self.root/"comsolbatch.exe"
        exe.touch()
        (self.root/"in.mph").write_text("fake")
        settings=Settings(self.root,"mock",True,comsol_exe=exe)
        def fake_run(cmd,**kwargs):
            self.assertFalse(kwargs["shell"])
            self.assertEqual(cmd[-2:],["-study","std1"])
            (self.root/"out.mph").write_text("test fixture")
            return type("Result",(),{"returncode":0})()
        with patch("swbridge.analysis.subprocess.run",side_effect=fake_run):
            result=run_comsol(settings,"in.mph","out.mph","std1")
        self.assertEqual(result["exit_code"],0)
        self.assertTrue((self.root/"out.mph.log").exists())

if __name__=="__main__":
    unittest.main()
