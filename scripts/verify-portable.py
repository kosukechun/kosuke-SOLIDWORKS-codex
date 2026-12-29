"""Actual executable/stdio smoke; no SOLIDWORKS installation needed on CI."""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def run():
    launcher=Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,"SWBRIDGE_BACKEND":"mock","SWBRIDGE_WORKSPACE":tmp,"SWBRIDGE_ALLOW_WRITE":"1","PYTHONUTF8":"1"}
        params=StdioServerParameters(command=str(launcher),args=["mcp"],env=env,cwd=str(launcher.parent))
        async with stdio_client(params) as (r,w):
            async with ClientSession(r,w) as session:
                await session.initialize()
                tools=await session.list_tools()
                assert len(tools.tools)==60, len(tools.tools)
                status=await session.call_tool("status",{})
                assert not status.isError and "mock" in str(status.content),status
                profile=await session.call_tool("preview_profile",{"profile":{"shape":"rectangle","width_mm":100,"height_mm":60,"depth_mm":30}})
                assert not profile.isError and "180000" in str(profile.content),profile
                unavailable=await session.call_tool("check_interference",{"expected_document":"demo.SLDASM","expected_configuration":"Default"})
                assert unavailable.isError,unavailable
    print("Frozen MCP protocol, 60 tools, native/fallback preview and mock refusal OK")

if __name__=="__main__":asyncio.run(run())
