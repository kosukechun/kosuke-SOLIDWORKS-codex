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

if __name__=="__main__":
    unittest.main()
