"""Optional local desktop operation console (Tkinter); no AI or network."""
import json
import tkinter as tk
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor
from .config import Settings
from .service import Service, TOOLS
from .cli import invoke

EXAMPLES={
    "status":{},
    "active_document":{},
    "list_cad_files":{"folder":".","limit":100,"recursive":True},
    "open_document":{"path":"demo/assembly.SLDASM","read_only":True},
    "document_dependencies":{"path":"demo/assembly.SLDASM"},
    "copy_document":{"source":"demo/plate.SLDPRT","output":"demo/plate_copy.SLDPRT"},
    "create_assembly":{"output":"demo/assembly.SLDASM"},
    "list_components":{"expected_document":"demo/assembly.SLDASM","limit":100},
    "add_components":{"expected_document":"demo/assembly.SLDASM","expected_configuration":"Default",
                      "components":[{"path":"demo/plate.SLDPRT","x_mm":0,"y_mm":0,"z_mm":0}]},
    "move_component":{"expected_document":"demo/assembly.SLDASM","expected_configuration":"Default",
                      "component_name":"plate-2","x_mm":120,"y_mm":0,"z_mm":0},
    "set_component_suppressed":{"expected_document":"demo/assembly.SLDASM","expected_configuration":"Default",
                                "component_name":"plate-2","suppressed":True},
    "save_assembly":{"expected_document":"demo/assembly.SLDASM","expected_configuration":"Default"},
    "list_features":{"expected_document":"practice.SLDPRT","limit":200},
    "list_dimensions":{"expected_document":"practice.SLDPRT","limit":200},
    "mass_properties":{"expected_document":"practice.SLDPRT"},
    "preview_profile":{"profile":{"shape":"rectangle","width_mm":100,"height_mm":60,"depth_mm":5}},
    "create_profile":{"output":"demo/plate.SLDPRT","profile":{"shape":"rectangle","width_mm":100,"height_mm":60,"depth_mm":5}},
    "create_flange":{"output":"demo/flange.SLDPRT","outer_mm":100,"bore_mm":40,"depth_mm":10,
                    "bolt_circle_mm":75,"bolt_diameter_mm":8,"bolt_count":6},
    "set_dimension":{"expected_document":"practice.SLDPRT","name":"D1@Sketch1","value":20,"unit":"mm"},
    "export_model":{"expected_document":"practice.SLDPRT","output":"demo/practice.step"},
}
# Placeholder examples. Discover actual component and study names before using.
_assembly_example={"expected_document":"demo/assembly.SLDASM","expected_configuration":"Default"}
for _tool,_args in {
    "list_mate_references":{"component_name":"plate-2","include_faces":False},
    "list_mates":{},
    "add_mate":{"first":{"component_name":"plate-1","kind":"plane","reference":"Front Plane"},
                "second":{"component_name":"plate-2","kind":"plane","reference":"Front Plane"},"mate_type":"coincident"},
    "rotate_component":{"component_name":"plate-2","axis":"z","angle_deg":90},
    "replace_component":{"component_name":"plate-2","replacement_path":"demo/new_plate.SLDPRT","replacement_configuration":"Default","reattach_mates":False},
    "check_interference":{"include_touching":False},
    "check_collision_path":{"component_name":"plate-2","x_mm":100,"y_mm":0,"z_mm":0,"samples":21},
    "get_component_color":{"component_name":"plate-2"},
    "set_component_color":{"component_name":"plate-2","color":"#FF0000","transparency":0},
    "get_bom":{"scope":"parts_only"},
    "export_bom_csv":{"scope":"parts_only","output":"demo/bom.csv"},
    "insert_bom_table":{"scope":"parts_only","bom_template":"demo/bom-standard.sldbomtbt"},
    "list_motion_studies":{},
    "create_motion_animation":{"study_name":"Demo rotation","animation":"turntable","duration_sec":10},
    "calculate_motion_study":{"study_name":"Demo rotation"},
    "export_motion_video":{"study_name":"Demo rotation","output":"demo/rotation.avi","fps":24},
}.items():
    EXAMPLES[_tool]={**_assembly_example,**_args}

WRITE={"create_profile","create_flange","set_dimension","switch_configuration","rebuild","save_part",
       "export_model","sweep_dimension","prepare_analysis_case","copy_document","create_assembly","add_components",
       "move_component","set_component_suppressed","save_assembly","add_mate","rotate_component","replace_component",
       "set_component_color","export_bom_csv","insert_bom_table","create_motion_animation","calculate_motion_study","export_motion_video"}

WRITE.update({"set_part_material","add_fillet","add_chamfer","add_loft","add_sweep","shape_snapshot","optimize_dimensions",
              "prepare_comsol_handoff","export_motion_plot","plot_motion_csv","convert_motion_mp4"})
_part_example={"expected_document":"demo/plate.SLDPRT","expected_configuration":"Default"}
for _tool,_args in {
    "get_part_material":{},"set_part_material":{"database":"demo/material.sldmat","material":"Example"},
    "list_part_edges":{"selected_only":True},"add_fillet":{"edge_ids":["REPLACE_WITH_DISCOVERED_ID"],"radius_mm":1},
    "add_chamfer":{"edge_ids":["REPLACE_WITH_DISCOVERED_ID"],"distance_mm":1},
    "add_loft":{"profiles":["Sketch1","Sketch2"]},"add_sweep":{"profile":"Sketch1","sweep_path":"Sketch2"},
    "shape_snapshot":{"output":"demo/before.json"},
    "optimize_dimensions":{"variables":[{"name":"D1@Sketch1","values":[20,30,40],"unit":"mm"}],"objective":"min_volume","report_csv":"demo/optimize.csv"}
}.items():EXAMPLES[_tool]={**_part_example,**_args}
EXAMPLES.update({"list_materials":{"database":"demo/material.sldmat"},
                 "compare_shapes":{"before":"demo/before.json","after":"demo/after.json"},
                 "list_motion_plots":{**_assembly_example,"study_name":"Motion Analysis 1"},
                 "export_motion_plot":{**_assembly_example,"study_name":"Motion Analysis 1","plot_name":"Plot1","output":"demo/motion.csv"},
                 "plot_motion_csv":{"source":"demo/motion.csv","output":"demo/motion.svg","skip_rows":1},
                 "convert_motion_mp4":{"source":"demo/rotation.avi","output":"demo/rotation.mp4"},
                 "prepare_comsol_handoff":{"step_path":"demo/model.step","case_folder":"demo/case1","materials":[],"boundaries":[],"mapping_confirmed":False}})
def main():
    settings=Settings.from_env()
    service=Service(settings)
    pool=ThreadPoolExecutor(max_workers=1)
    root=tk.Tk()
    root.title("Kosuke CAD Bridge — Local Console")
    root.geometry("900x660")
    root.minsize(680,480)
    root.columnconfigure(0,weight=1)
    root.rowconfigure(3,weight=1)
    root.rowconfigure(5,weight=2)
    header=ttk.Frame(root,padding=10); header.grid(row=0,column=0,sticky="ew")
    ttk.Label(header,text=f"Backend: {settings.backend} | CAD: {settings.cad_engine} | Write: {'enabled' if settings.allow_write else 'disabled'}").pack(anchor="w")
    ttk.Label(header,text=str(settings.workspace)).pack(anchor="w")
    bar=ttk.Frame(root,padding=(10,0));bar.grid(row=1,column=0,sticky="ew")
    ttk.Label(bar,text="Operation").pack(side="left")
    selection=tk.StringVar(value="status")
    combo=ttk.Combobox(bar,values=TOOLS,state="readonly",textvariable=selection,width=28)
    combo.pack(side="left",padx=8)
    ttk.Label(root,text="JSON arguments").grid(row=2,column=0,sticky="w",padx=10)
    arguments=tk.Text(root,height=8,wrap="none",font=("Consolas",11))
    arguments.grid(row=3,column=0,sticky="nsew",padx=10)
    ttk.Label(root,text="Result").grid(row=4,column=0,sticky="w",padx=10,pady=(8,0))
    result=tk.Text(root,height=12,wrap="word",font=("Consolas",10),state="disabled")
    result.grid(row=5,column=0,sticky="nsew",padx=10,pady=(0,10))
    busy=None
    def update_result(message):
        result.configure(state="normal");result.delete("1.0","end");result.insert("1.0",message);result.configure(state="disabled")
    def load_example(_=None):
        arguments.delete("1.0","end");arguments.insert("1.0",json.dumps(EXAMPLES.get(selection.get(),{}),ensure_ascii=False,indent=2))
    def poll():
        nonlocal busy
        if not busy.done():
            root.after(100,poll);return
        try: update_result(json.dumps(busy.result(),ensure_ascii=False,indent=2,allow_nan=False,default=str))
        except Exception as e: update_result(f"{type(e).__name__}: {e}")
        busy=None;run_button.configure(state="normal")
    def run():
        nonlocal busy
        if busy is not None:return
        try:
            args=json.loads(arguments.get("1.0","end"))
            if not isinstance(args,dict):raise ValueError("JSON object required")
        except Exception as e:
            update_result(str(e));return
        name=selection.get()
        if name in WRITE or (name=="open_document" and args.get("read_only",True) is False):
            if not messagebox.askyesno("Confirm CAD operation",f"Execute {name} on approved workspace copy?"):
                return
        run_button.configure(state="disabled");update_result("Running...")
        busy=pool.submit(invoke,service,name,args);root.after(100,poll)
    def close():
        if busy is not None:
            messagebox.showinfo("CAD operation in progress","Wait for it to finish; do not interrupt a write.")
            return
        service.close();pool.shutdown();root.destroy()
    run_button=ttk.Button(bar,text="Run",command=run);run_button.pack(side="left")
    ttk.Button(bar,text="Reset example",command=load_example).pack(side="left",padx=7)
    combo.bind("<<ComboboxSelected>>",load_example)
    root.protocol("WM_DELETE_WINDOW",close)
    load_example()
    root.mainloop()

if __name__=="__main__":
    main()
