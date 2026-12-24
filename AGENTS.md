# Development and usage instructions
- Work only with approved synthetic models and explicit workspace files.
- Keep MCP and CLI behavior in the shared Service layer; add typed tools with explicit units.
- Never introduce arbitrary execution into MCP, automatic overwrite of exports, hidden network calls, or automatic access to production CAD data.
- Do not edit company documents or commit CAD/MPH/CSV results, credentials, workspaces or local configuration.
- Before editing a model, identify the active document and configuration. Report rebuild/error codes; do not claim success based on API call alone.
- Keep Japanese setup, tool reference and verification documents synchronized with implementations.
- Run python -m unittest discover -s tests -v before committing; clearly disclose actual CAD/solver validation status.
