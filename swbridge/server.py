"""Local stdio MCP entry point. stdout is reserved for MCP protocol."""
import logging
from mcp.server.fastmcp import FastMCP
from .config import Settings
from .service import Service, TOOLS

def build_server(service:Service)->FastMCP:
    mcp=FastMCP("Kosuke SOLIDWORKS",instructions=(
        "Use only approved practice copies in the workspace. Check status and active_document first. "
        "Read before write; ask the user before editing, saving or running sweeps. "
        "For existing assembly files inspect dependencies, use independent Pack and Go practice copies, and use exact active assembly/configuration/instance names. "
        "Creating a part changes the active document: reopen the intended assembly editable before insertion. Never save references implicitly. "
        "Use explicit units and exact document/dimension names. Verify results in SOLIDWORKS. "
        "For mates, discover exact references, confirm orientation and intent; never infer collision-free movement or physical validity. "
        "For native Motion Study, confirm the tab, type, duration, solver and output; do not automatically rerun on errors/timeouts. "
        "For engineering features confirm explicit edges/sketches, materials and units; COMSOL handoff requires user-confirmed entity IDs and never runs a solver. "
        "Optimization is a discrete grid, never certify strength or thermal performance. Mock is simulation only; analysis case manifests do not solve physics."))
    for name in TOOLS:
        mcp.add_tool(getattr(service,name),name=name)
    return mcp

def main():
    logging.basicConfig(level=logging.WARNING)
    service=Service(Settings.from_env())
    try:
        build_server(service).run(transport="stdio")
    finally:
        service.close()

if __name__=="__main__":
    main()
