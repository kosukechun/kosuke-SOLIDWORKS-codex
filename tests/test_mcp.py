import os
import sys
import tempfile
import unittest
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from swbridge.service import TOOLS

class TransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_stdio(self):
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,SWBRIDGE_BACKEND="mock",SWBRIDGE_WORKSPACE=tmp,SWBRIDGE_ALLOW_WRITE="0")
            params=StdioServerParameters(command=sys.executable,args=["-m","swbridge.server"],
                                         env=env,cwd=str(Path(__file__).resolve().parents[1]))
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    found=await session.list_tools()
                    self.assertEqual(set(t.name for t in found.tools),set(TOOLS))
                    r=await session.call_tool("status",{})
                    self.assertFalse(r.isError)
                    self.assertIn("mock",str(r.content))
                    r=await session.call_tool("preview_profile",{"profile":{"shape":"circle","diameter_mm":10,"depth_mm":2}})
                    self.assertFalse(r.isError)
                    r=await session.call_tool("set_dimension",{"expected_document":"demo.SLDPRT","name":"depth@MockExtrude","value":2,"unit":"mm"})
                    self.assertTrue(r.isError)

    async def test_assembly_mock_stdio(self):
        # Exercise the real MCP wire protocol in one persistent simulated session.
        # No CAD files are produced and no actual COM APIs are called.
        with tempfile.TemporaryDirectory() as tmp:
            env=dict(os.environ,SWBRIDGE_BACKEND="mock",SWBRIDGE_WORKSPACE=tmp,SWBRIDGE_ALLOW_WRITE="1")
            params=StdioServerParameters(command=sys.executable,args=["-m","swbridge.server"],
                                         env=env,cwd=str(Path(__file__).resolve().parents[1]))
            async with stdio_client(params) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    steps=[
                        ("create_profile",{"output":"test.SLDPRT","profile":{"shape":"rectangle","width_mm":10,"height_mm":20,"depth_mm":5}}),
                        ("create_assembly",{"output":"test.SLDASM"}),
                        ("add_components",{"expected_document":"test.SLDASM","expected_configuration":"Default",
                                           "components":[{"path":"test.SLDPRT"},{"path":"test.SLDPRT","x_mm":30}]}),
                        ("move_component",{"expected_document":"test.SLDASM","expected_configuration":"Default",
                                           "component_name":"test-2","x_mm":50,"y_mm":0,"z_mm":0}),
                        ("set_component_suppressed",{"expected_document":"test.SLDASM","expected_configuration":"Default",
                                                     "component_name":"test-2","suppressed":True}),
                        ("list_components",{"expected_document":"test.SLDASM","offset":1,"limit":1}),
                    ]
                    for name,args in steps:
                        r=await session.call_tool(name,args)
                        self.assertFalse(r.isError,msg=f"{name}: {r.content}")
                    self.assertIn("test-2",str(r.content))
                    self.assertIn("simulation_only",str(r.content))
                    self.assertFalse((Path(tmp)/"test.SLDASM").exists())
                    found=await session.list_tools()
                    tools={t.name:t for t in found.tools}
                    self.assertEqual(len(tools),60)
                    self.assertIn("first",tools["add_mate"].inputSchema["properties"])
                    self.assertIn("study_name",tools["export_motion_video"].inputSchema["properties"])
                    r=await session.call_tool("check_interference",{"expected_document":"test.SLDASM","expected_configuration":"Default"})
                    self.assertTrue(r.isError)
                    r=await session.call_tool("export_motion_video",{"expected_document":"test.SLDASM","expected_configuration":"Default","study_name":"sample","output":"test.avi"})
                    self.assertTrue(r.isError)
                    self.assertFalse((Path(tmp)/"test.avi").exists())

if __name__=="__main__":
    unittest.main()
