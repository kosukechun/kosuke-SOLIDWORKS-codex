import json
import os
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch
from swbridge.config import Settings,BridgeError
from swbridge.csharp_backend import CSharpBackend,StdioTransport
from swbridge.geometry import Profile
from swbridge.service import Service
from swbridge import native_kernel

class FakeTransport:
    def __init__(self): self.requests=[];self.fail=False;self.closed=False
    def invoke(self,text):
        r=json.loads(text);self.requests.append(r)
        return json.dumps({"id":r["id"],"ok":not self.fail,"result":{"connected":True,"engine":"csharp"},
                           "error":"fake failure","type":"TestError"})
    def close(self): self.closed=True

class HybridTests(unittest.TestCase):
    def test_default_csharp(self):
        with tempfile.TemporaryDirectory() as t:
            s=Service(Settings(Path(t)))
            self.assertIsInstance(s.cad,CSharpBackend)
            s.close()
    def test_legacy_explicit(self):
        from swbridge.solidworks import SolidWorksBackend
        with tempfile.TemporaryDirectory() as t:
            self.assertIsInstance(Service(Settings(Path(t),cad_engine="python")).cad,SolidWorksBackend)
    def test_adapter_serializes_requests(self):
        with tempfile.TemporaryDirectory() as t:
            fake=FakeTransport(); b=CSharpBackend(Settings(Path(t)),fake)
            b.status()
            b.create_profile(Path(t)/"demo.SLDPRT",Profile(shape="circle",diameter_mm=10,depth_mm=2))
            r=fake.requests[-1]
            self.assertEqual(r["method"],"create_profile")
            self.assertEqual(r["args"]["profile"]["diameter_mm"],10)
            self.assertEqual([x["id"] for x in fake.requests],[1,2])
            fake.fail=True
            with self.assertRaises(BridgeError):b.status()
            b.close();self.assertTrue(fake.closed)
    def test_persistent_stdio_transport(self):
        # Real child-process IPC protocol test, not a substitute for running C# COM.
        code="import sys,json\nfor line in sys.stdin:\n r=json.loads(line);print(json.dumps(dict(id=r['id'],ok=True,result=dict(pid=__import__('os').getpid()))),flush=True)"
        t=StdioTransport([sys.executable,"-u","-c",code],dict(os.environ),timeout=5)
        try:
            a=json.loads(t.invoke('{"id":1}'));b=json.loads(t.invoke('{"id":2}'))
            self.assertEqual(a["result"]["pid"],b["result"]["pid"])
            self.assertEqual(b["id"],2)
        finally:t.close()
    def test_native_fallback(self):
        with patch.dict(os.environ,{"SWBRIDGE_NATIVE_MODE":"python"}):
            self.assertEqual(native_kernel.engine(),"python")
            self.assertEqual(Profile(shape="rectangle",width_mm=4,height_mm=3,depth_mm=2).volume_mm3(),24)
    def test_native_required_missing(self):
        with patch.object(native_kernel,"_native",None),patch.dict(os.environ,{"SWBRIDGE_NATIVE_MODE":"required"}):
            with self.assertRaises(RuntimeError):native_kernel.engine()

if __name__=="__main__":unittest.main()
