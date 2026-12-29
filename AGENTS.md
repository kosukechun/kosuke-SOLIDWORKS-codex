# Development and usage instructions
- Work only with approved synthetic models and explicit workspace files.
- Keep MCP and CLI behavior in the shared Service layer; add typed tools with explicit units.
- Never introduce arbitrary execution into MCP, automatic overwrite of exports, hidden network calls, or automatic access to production CAD data.
- Do not edit company documents or commit CAD/MPH/CSV results, credentials, workspaces or local configuration.
- Before editing a model, identify the active document and configuration. Report rebuild/error codes; do not claim success based on API call alone.
- Keep Japanese setup, tool reference and verification documents synchronized with implementations.
- Run python -m unittest discover -s tests -v before committing; clearly disclose actual CAD/solver validation status.

## First-use tutorial / 初回チュートリアル
- In this project, when the user asks exactly 「長方形の箱を作成して」 without dimensions, interpret it as the introductory synthetic **solid rectangular block**, not a hollow box. Default dimensions: width 100 mm, height 60 mm, extrusion depth 30 mm, no holes. If the user specifies another shape or dimensions, follow those instead; clarify if they mean a hollow container.
- Use the registered solidworks MCP tools, not arbitrary scripts or macros. Check status first (real SOLIDWORKS, connected, write allowed). Check the active document where applicable; if no saved document is open, that is normal for a new standalone part. Never edit the existing active document for this tutorial.
- Preview the profile. Explain the intended shape, dimensions and new output before creating, and obtain any required user approval for creation/saving. The intended output is `demo/first_box.SLDPRT` relative to the configured workspace; choose an unused filename if it exists. Never overwrite. If the configured backend is mock or creation is blocked, report it instead of claiming a CAD file was made.
- Use `create_profile` with rectangle, width_mm=100, height_mm=60, depth_mm=30, holes=[]. After creation verify the save result, actual CAD volume (180000 mm³ = 0.00018 m³ for the defaults), and filename. Tell the user where to see the new SOLIDWORKS model. See `docs/00_first_box_ja.md` for the full beginner walkthrough.

## Assembly and existing-file workflows
- Read only explicitly approved files within the workspace. Use list_cad_files only in the selected folder, then document_dependencies before opening part/assembly; stop on missing/outside/unknown references. Recommend a separately prepared SOLIDWORKS Pack and Go copy for editing existing assemblies, not a lone SLDASM copy.
- For creating an assembly: confirm new output and blank .asmdot, create the part files first, create_assembly, obtain actual active configuration, add_components with explicit mm origin positions. The insertion creates instances, not mates. Never infer collision-free geometry or complete constraint.
- For adding a newly created part to an existing assembly: after part creation, open the intended assembly editable, verify active path/configuration and read component list before add_components. Use actual component names for move/suppression. Refuse moving fixed or mated components; no implicit mate deletion or fix/unfix.
- New file creation and copying cannot overwrite. copy_document is a saved-byte same-directory copy that shares dependencies, not a Pack and Go. Addition/move/suppression do not save. Confirm user intent before save_assembly/save_part and verify results. Do not retry automatically after partial CAD writes or timeouts.
- C# protocol 4 required for v0.5 advanced assembly and motion operations. See docs/07_assembly_ja.md. Mock never produces real CAD.

## Advanced assembly and Motion Study (v0.4)
- Use list_components/list_mate_references and exact active configuration; confirm face/plane/axis, mate type and alignment. Do not guess a face from area or choose references solely by name similarity. Inspect each mate; no implicit deletion.
- Interference is static; sampled translation tests are hypothetical, not continuous collision detection or mate-constrained mechanism motion. Resolve lightweight components; never claim clear from incomplete data.
- Replacement affects one top-level instance: verify new file and exact configuration and mate reattachment. Do not retry failed/partial writes; check solver state.
- Appearance is not physical material. BOM CSV is instance counting; verify native table quantities and custom numbering in UI.
- Motion Study tools operate actual SOLIDWORKS tabs. Confirm unique new or exact existing study name and type. Turntable is view rotation, not a motor. Explode/collapse require existing exploded view. Calculate existing Basic Motion/Motion Analysis only by explicit request; no physical accuracy guarantee. AVI exports local only, not automatic assembly save. Stop on timeout/codec dialog.
- See docs/08_advanced_assembly_motion_ja.md for usage and Windows acceptance checks.

## Engineering v0.5
- Confirm persistent edge IDs or exact existing sketch names, feature scope and configuration before editing; never infer faces from area or save failed features.
- Physical material is distinct from appearance; verify actual material database units, per-body and simulation settings.
- COMSOL handoff only generates fixed Java source and manifest; never guess COMSOL boundaries or claim a solved model. User must verify geometry mapping/units and compile/review locally.
- Grid optimization restores driving values, checks geometry metrics and never claims thermal/structural optimality. Do not apply the candidate without approval.
- MP4 requires approved local FFmpeg; never fetch executables implicitly. Motion CSV data must come from actual calculated plots.
- Use protocol 4, current portable build, and docs/09 and 10. Windows CI is not actual SOLIDWORKS testing.
