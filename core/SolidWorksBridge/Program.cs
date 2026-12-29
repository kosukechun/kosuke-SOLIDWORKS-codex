using System.Collections.Concurrent;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace Kosuke.Cad;

internal static class Program
{
    [STAThread]
    public static int Main()
    {
        Console.InputEncoding = new UTF8Encoding(false);
        Console.OutputEncoding = new UTF8Encoding(false);
        var bridge = new CadBridge();
        string? line;
        while ((line = Console.ReadLine()) != null)
        {
            Console.WriteLine(bridge.Handle(line));
            Console.Out.Flush();
        }
        return 0;
    }
}

/// <summary>Optional Python.NET entry point. COM operations are dispatched to one dedicated STA.</summary>
public sealed class BridgeSession : IDisposable
{
    private sealed record Work(string Json, TaskCompletionSource<string> Completion);
    private readonly BlockingCollection<Work> queue = new();
    private readonly Thread thread;
    private int disposed;
    public BridgeSession(string workspace, bool allowWrite, string? partTemplate, string? assemblyTemplate=null)
    {
        thread = new Thread(() =>
        {
            var backend = new CadBridge(workspace, allowWrite, partTemplate, assemblyTemplate);
            foreach (var work in queue.GetConsumingEnumerable())
            {
                try { work.Completion.SetResult(backend.Handle(work.Json)); }
                catch (Exception ex) { work.Completion.SetException(ex); }
            }
        }) { IsBackground = true, Name = "SolidWorks COM STA" };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
    }
    public string Invoke(string request)
    {
        if (Volatile.Read(ref disposed) != 0) throw new ObjectDisposedException(nameof(BridgeSession));
        var completion = new TaskCompletionSource<string>(TaskCreationOptions.RunContinuationsAsynchronously);
        queue.Add(new Work(request, completion));
        return completion.Task.GetAwaiter().GetResult();
    }
    public void Dispose()
    {
        if (Interlocked.Exchange(ref disposed, 1) == 0)
        {
            queue.CompleteAdding();
            // No forced cancellation of a COM command; a dialog may block the worker.
            if (thread.Join(TimeSpan.FromSeconds(2))) queue.Dispose();
        }
    }
}

internal static class Rot
{
    [DllImport("ole32.dll", CharSet = CharSet.Unicode)]
    private static extern int CLSIDFromProgID(string progId, out Guid clsid);
    [DllImport("oleaut32.dll")]
    private static extern int GetActiveObject(ref Guid clsid, IntPtr reserved,
        [MarshalAs(UnmanagedType.IUnknown)] out object instance);
    public static object SolidWorks()
    {
        if (!OperatingSystem.IsWindows()) throw new PlatformNotSupportedException("Native Windows required");
        try
        {
            Marshal.ThrowExceptionForHR(CLSIDFromProgID("SldWorks.Application", out var clsid));
            Marshal.ThrowExceptionForHR(GetActiveObject(ref clsid, IntPtr.Zero, out var app));
            return app;
        }
        catch (Exception ex)
        {
            throw new InvalidOperationException("Start SOLIDWORKS under the same Windows user/session.", ex);
        }
    }
}

internal sealed partial class CadBridge
{
    private readonly string workspace;
    private readonly bool allowWrite;
    private readonly string? partTemplate;
    private readonly string? assemblyTemplate;
    public CadBridge(string? workspace=null, bool? allowWrite=null, string? partTemplate=null, string? assemblyTemplate=null)
    {
        this.workspace=Path.GetFullPath(workspace??Environment.GetEnvironmentVariable("SWBRIDGE_WORKSPACE")??"work");
        this.allowWrite=allowWrite??(Environment.GetEnvironmentVariable("SWBRIDGE_ALLOW_WRITE")=="1");
        this.partTemplate=partTemplate??Environment.GetEnvironmentVariable("SWBRIDGE_PART_TEMPLATE");
        this.assemblyTemplate=assemblyTemplate??Environment.GetEnvironmentVariable("SWBRIDGE_ASSEMBLY_TEMPLATE");
    }
    private string Workspace => workspace;
    private static string Str(JsonElement obj, string key) => obj.GetProperty(key).GetString()
        ?? throw new ArgumentException($"Missing {key}");
    private static double Num(JsonElement obj, string key)
    {
        double n = obj.GetProperty(key).GetDouble();
        if (!double.IsFinite(n)) throw new ArgumentException($"{key} must be finite");
        return n;
    }
    private void RequireWrite()
    {
        if (!allowWrite)
            throw new InvalidOperationException("Read-only mode; use approved workspace copies.");
    }
    // Python also resolves symlinks/junctions before passing a path. This second check
    // confines ordinary paths and rejects reparse points under the configured root.
    private string Within(string path, bool exists = false, bool fresh = false, params string[] extensions)
    {
        var root = Workspace;
        var full = Path.GetFullPath(path, root);
        var relative = Path.GetRelativePath(root, full);
        if (relative == "." || relative == ".." || relative.StartsWith(".." + Path.DirectorySeparatorChar)
            || Path.IsPathRooted(relative) || relative.Contains(':'))
            throw new InvalidOperationException("Path must be inside workspace");
        var cursor = root;
        foreach (var component in relative.Split(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar))
        {
            cursor = Path.Combine(cursor, component);
            if ((File.Exists(cursor) || Directory.Exists(cursor)) &&
                (File.GetAttributes(cursor) & FileAttributes.ReparsePoint) != 0)
                throw new InvalidOperationException("Reparse point below workspace is not allowed");
        }
        if (extensions.Length > 0 && !extensions.Contains(Path.GetExtension(full).ToLowerInvariant()))
            throw new ArgumentException("Invalid file extension");
        if (exists && !File.Exists(full)) throw new FileNotFoundException("Workspace input missing.");
        if (fresh && (File.Exists(full) || Directory.Exists(full))) throw new IOException("Refusing to overwrite");
        return full;
    }
    private static int DocCode(string path) => Path.GetExtension(path).ToLowerInvariant() switch
    {
        ".sldprt" => 1, ".sldasm" => 2, ".slddrw" => 3, _ => throw new ArgumentException("Unknown CAD extension")
    };
    private static string DocKind(string path) => DocCode(path) switch { 1 => "part", 2 => "assembly", _ => "drawing" };
    private static Dictionary<string, object?> Identity(dynamic doc, string? knownPath = null)
    {
        string path = (string)doc.GetPathName();
        var kind=DocKind(knownPath ?? path);
        var result=new Dictionary<string,object?> { ["title"] = (string)doc.GetTitle(), ["path"] = path,
                      ["type"] = kind, ["actual_read_only"]=(bool)doc.IsOpenedReadOnly() };
        if(kind!="drawing") result["configuration"]=ActiveConfig((object)doc);
        return result;
    }
    private dynamic Active(dynamic app, string? expected = null, bool part = false, bool write = false)
    {
        dynamic? doc = app.ActiveDoc;
        if (doc is null) throw new InvalidOperationException("No active document");
        string path = (string)doc.GetPathName();
        if (string.IsNullOrEmpty(path)) throw new InvalidOperationException("Save approved practice copy first.");
        string actual = Within(path, exists: true, extensions: new[]{".sldprt",".sldasm",".slddrw"});
        if (expected is not null && !string.Equals(actual, Within(expected, exists:true), StringComparison.OrdinalIgnoreCase))
            throw new InvalidOperationException("Active document differs from expected path.");
        if (part && DocCode(actual) != 1) throw new InvalidOperationException("Part required");
        if (write)
        {
            RequireWrite();
            if ((bool)doc.IsOpenedReadOnly()) throw new InvalidOperationException("Document opened read-only");
        }
        return doc;
    }
    private static IEnumerable<object> Features(dynamic doc, int max = 2000)
    {
        dynamic? feature = doc.FirstFeature();
        for (int i = 0; feature is not null && i < max; i++)
        {
            yield return (object)feature;
            feature = feature.GetNextFeature();
        }
    }
    private static object[] AsArray(object? raw)
    {
        return raw is Array array ? array.Cast<object>().ToArray() : Array.Empty<object>();
    }
    private static string ActiveConfig(dynamic doc) => (string)doc.ConfigurationManager.ActiveConfiguration.Name;
    private static bool Approx(double a, double b) => Math.Abs(a-b) <= Math.Max(Math.Abs(b)*1e-8, 1e-12);
    private static dynamic Dimension(dynamic doc, string name)
        => doc.Parameter(name) ?? throw new InvalidOperationException("Dimension not found; use exact name D1@Sketch1.");
    private static Dictionary<string, object?> Mass(dynamic doc)
    {
        dynamic? mass = doc.Extension.CreateMassProperty();
        if (mass is null) throw new InvalidOperationException("Mass properties unavailable");
        mass.UseSystemUnits = true;
        return new()
        {
            ["mass_kg"] = (double)mass.Mass, ["volume_m3"] = (double)mass.Volume,
            ["surface_area_m2"] = (double)mass.SurfaceArea,
            ["center_of_mass_m"] = AsArray((object?)mass.CenterOfMass).Select(x=>Convert.ToDouble(x)).ToArray(),
            ["note"] = "SOLIDWORKS values; verify materials, configuration and overrides"
        };
    }
    private Dictionary<string, object?> SaveAs(dynamic doc, string path)
    {
        RequireWrite();
        path = Within(path, fresh:true, extensions:new[]{".sldprt",".sldasm",".step",".stp",".stl",".pdf"});
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        int errors = 0, warnings = 0;
        doc.ClearSelection2(true);
        bool ok = doc.Extension.SaveAs3(path, 0, 1, null, null, out errors, out warnings);
        if (!ok || errors != 0 || !File.Exists(path) || new FileInfo(path).Length == 0)
            throw new IOException($"SaveAs failed errors={errors}, warnings={warnings}; inspect partial file.");
        return new() { ["path"] = path, ["saved"] = true, ["warnings"] = warnings };
    }
    private object Open(dynamic app, JsonElement a)
    {
        string path = Within(Str(a,"path"), exists:true, extensions:new[]{".sldprt",".sldasm",".slddrw"});
        bool readOnly = a.GetProperty("read_only").GetBoolean();
        if (!readOnly) { RequireWrite(); if (DocCode(path)==3) throw new InvalidOperationException("Editable open only for parts and assemblies"); }
        RequireLocal(DiskDependencies((object)app,path));
        int errors=0, warnings=0;
        dynamic? doc = app.OpenDoc6(path,DocCode(path),1|(readOnly?2:0),"",ref errors,ref warnings);
        if (doc is null || errors != 0) throw new IOException($"OpenDoc6 failed: errors={errors}, warnings={warnings}");
        if(!SamePath((string)doc.GetPathName(),path)) throw new InvalidOperationException("Opened document differs from requested path");
        if(DocCode(path)==2) CheckAssemblyReferences((object)doc);
        else RequireLocal(ParseDependencies((object?)doc.GetDependencies2(true,false,false)));
        bool actualReadOnly=(bool)doc.IsOpenedReadOnly();
        if(!readOnly && actualReadOnly) throw new InvalidOperationException("Document is opened read-only; reopen approved copy manually");
        // OpenDoc6 does not always activate existing docs. Activate explicitly without an automatic rebuild.
        int activation=0;
        dynamic? active=app.ActiveDoc;
        if(active is null || string.IsNullOrEmpty((string)active.GetPathName()) || !SamePath((string)active.GetPathName(),path))
            {
            app.ActivateDoc3(Path.GetFileName(path),false,1,ref activation);
            active=app.ActiveDoc;
        }
        bool isActive=active is not null && !string.IsNullOrEmpty((string)active.GetPathName()) && SamePath((string)active.GetPathName(),path);
        Dictionary<string,object?> r = Identity(doc);
        r["warnings"]=warnings; r["requested_read_only"]=readOnly; r["actual_read_only"]=actualReadOnly;
        r["active"]=isActive; r["activation_code"]=activation;
        if(DocCode(path)!=3) r["configuration"]=ActiveConfig(doc);
        r["note"]=isActive ? "Check warnings; already open document may retain its prior read-only state" : "Activate exact document manually before further tools";
        return r;
    }
    private object ListFeatures(dynamic doc, int limit)
    {
        var rows = new List<object>();
        foreach (var f in Features((object)doc,limit+1))
        {
            dynamic feature=f;
            rows.Add(new { name=(string)feature.Name, type=(string)feature.GetTypeName2() });
        }
        return new { features=rows.Take(limit).ToArray(), truncated=rows.Count>limit, scope="top-level features" };
    }
    private object ListDimensions(dynamic doc, int limit)
    {
        var rows=new List<object>(); var names=new HashSet<string>(); int skipped=0;
        foreach (var f in Features((object)doc))
        {
            dynamic feature=f;
            try
            {
                dynamic? dd=feature.GetFirstDisplayDimension();
                for (int j=0; dd is not null && j<1000; j++)
                {
                    dynamic? d=dd.GetDimension2(0);
                    if (d is not null)
                    {
                        string name=(string)d.FullName;
                        if (names.Add(name)) rows.Add(new {name,value_si=(double)d.SystemValue,read_only=(bool)d.ReadOnly});
                    }
                    if (rows.Count>limit) return new {dimensions=rows.Take(limit).ToArray(),truncated=true,skipped_features=skipped};
                    dd=feature.GetNextDisplayDimension(dd);
                }
            }
            catch { skipped++; }
        }
        return new { dimensions=rows.ToArray(),truncated=false,skipped_features=skipped,scope="discoverable display dimensions; may be incomplete" };
    }
    private object SwitchConfig(dynamic doc,string name)
    {
        string old = ActiveConfig(doc);
        if (!AsArray((object?)doc.GetConfigurationNames()).Any(n=>Convert.ToString(n)==name))
            throw new ArgumentException("Unknown configuration");
        try
        {
            if (!(bool)doc.ShowConfiguration2(name) || !(bool)doc.EditRebuild3() || ActiveConfig(doc)!=name)
                throw new InvalidOperationException("Activation/rebuild failed");
            if(DocCode((string)doc.GetPathName())==2) CheckAssemblyReferences((object)doc);
        }
        catch (Exception ex)
        {
            bool rollback=false;
            try { rollback=(bool)doc.ShowConfiguration2(old) && (bool)doc.EditRebuild3() && ActiveConfig(doc)==old; }
            catch { }
            throw new InvalidOperationException($"Configuration switch failed; rollback verified={rollback}",ex);
        }
        return new {previous=old,active=name,rebuilt=true,saved=false};
    }
    private static object ChangeDimension(dynamic doc,string name,double value)
    {
        dynamic d=Dimension(doc,name);
        if ((bool)d.ReadOnly) throw new InvalidOperationException("Dimension is read-only/driven");
        double old=(double)d.SystemValue;
        try
        {
            int code=(int)d.SetSystemValue3(value,1,null);
            if (code!=0 || !(bool)doc.EditRebuild3()) throw new InvalidOperationException($"Dimension/rebuild failed: {code}");
            double actual=(double)d.SystemValue;
            if (!Approx(actual,value)) throw new InvalidOperationException("Dimension does not match requested value");
            return new {name,previous_si=old,value_si=actual,rebuilt=true,saved=false};
        }
        catch (Exception ex)
        {
            bool restored=false;
            try { restored=(int)d.SetSystemValue3(old,1,null)==0 && (bool)doc.EditRebuild3() && Approx((double)d.SystemValue,old); }
            catch { }
            throw new InvalidOperationException($"Dimension change failed; rollback verified={restored}. Inspect part before saving.",ex);
        }
    }
    private sealed record Hole(double x,double y,double d);
    private object CreateProfile(dynamic app, JsonElement a)
    {
        RequireWrite();
        string target=Within(Str(a,"path"),fresh:true,extensions:new[]{".sldprt"});
        string template=DefaultTemplate((object)app,false) ?? "";
        if (!File.Exists(template) || Path.GetExtension(template).ToLowerInvariant()!=".prtdot")
            throw new ArgumentException("Set SWBRIDGE_PART_TEMPLATE to a blank .prtdot");
        var p=a.GetProperty("profile"); string shape=Str(p,"shape");
        double depth=Num(p,"depth_mm"), width=0,height=0,diameter=0;
        if (depth<=0 || depth>100000) throw new ArgumentException("Invalid depth");
        double area;
        if (shape=="rectangle") { width=Num(p,"width_mm");height=Num(p,"height_mm");
            if(width<=0||height<=0||width>100000||height>100000) throw new ArgumentException("Invalid rectangle");
            area=width*height; }
        else if (shape=="circle") { diameter=Num(p,"diameter_mm");
            if(diameter<=0||diameter>100000) throw new ArgumentException("Invalid circle");
            area=Math.PI*Math.Pow(diameter/2,2); }
        else throw new ArgumentException("Unknown profile");
        var holes=new List<Hole>();
        foreach (var h in p.GetProperty("holes").EnumerateArray())
        {
            var next=new Hole(Num(h,"x_mm"),Num(h,"y_mm"),Num(h,"diameter_mm"));
            if (next.d<=0 || next.d>100000 || holes.Count>=200) throw new ArgumentException("Invalid hole");
            double r=next.d/2;
            bool inside=shape=="rectangle"?Math.Abs(next.x)+r<width/2&&Math.Abs(next.y)+r<height/2:
                Math.Sqrt(next.x*next.x+next.y*next.y)+r<diameter/2;
            if (!inside || holes.Any(hh=>Math.Sqrt(Math.Pow(hh.x-next.x,2)+Math.Pow(hh.y-next.y,2))<=hh.d/2+r))
                throw new ArgumentException("Hole overlaps/touches/outside");
            area-=Math.PI*r*r; holes.Add(next);
        }
        dynamic? doc=app.NewDocument(template,0,0.0,0.0);
        if (doc is null) throw new InvalidOperationException("NewDocument failed");
        try
        {
            var existing=Features((object)doc).Select(x=>(string)((dynamic)x).Name).ToHashSet();
            object? plane=Features((object)doc).FirstOrDefault(x=>(string)((dynamic)x).GetTypeName2()=="RefPlane");
            if (plane is null) throw new InvalidOperationException("Reference plane missing");
            doc.ClearSelection2(true); dynamic first=plane;
            if (!(bool)first.Select2(false,0)) throw new InvalidOperationException("Plane selection failed");
            dynamic sm=doc.SketchManager; sm.InsertSketch(true);
            if (sm.ActiveSketch is null) throw new InvalidOperationException("Unable to enter sketch");
            if(shape=="rectangle")
            {
                if (AsArray((object?)sm.CreateCenterRectangle(0.0,0.0,0.0,width/2000,height/2000,0.0)).Length==0)
                    throw new InvalidOperationException("Rectangle creation failed");
            }
            else if (sm.CreateCircleByRadius(0.0,0.0,0.0,diameter/2000) is null)
                throw new InvalidOperationException("Circle creation failed");
            foreach(var h in holes)
                if (sm.CreateCircleByRadius(h.x/1000,h.y/1000,0.0,h.d/2000) is null)
                    throw new InvalidOperationException("Hole creation failed");
            sm.InsertSketch(true);
            var sketches=Features((object)doc).Where(x=>!existing.Contains((string)((dynamic)x).Name)
                 && (string)((dynamic)x).GetTypeName2()=="ProfileFeature").ToArray();
            if (sketches.Length!=1) throw new InvalidOperationException("New sketch not uniquely identified");
            doc.ClearSelection2(true); dynamic sketch=sketches[0];
            if (!(bool)sketch.Select2(false,0)) throw new InvalidOperationException("Sketch selection failed");
            dynamic feature=doc.FeatureManager.FeatureExtrusion2(true,false,false,0,0,depth/1000,0.0,
                 false,false,false,false,0.0,0.0,false,false,false,false,true,false,true,0,0.0,false);
            if (feature is null || !(bool)doc.EditRebuild3()) throw new InvalidOperationException("Extrusion/rebuild failed");
            doc.ClearSelection2(true);
            Dictionary<string,object?> props=Mass(doc);
            double measured=(double)props["volume_m3"]!;
            double expected=area*depth*1e-9;
            if (Math.Abs(measured-expected)>Math.Max(expected*1e-5,1e-15))
                throw new InvalidOperationException("CAD volume does not match expected profile.");
            Dictionary<string,object?> r=SaveAs(doc,target);
            r["feature"]=(string)feature.Name; r["volume_m3"]=measured;
            return r;
        }
        catch(Exception ex)
        {
            throw new InvalidOperationException("Creation failed; inspect unsaved new part (not automatically closed): "+ex.Message,ex);
        }
    }
    private object Execute(string method,JsonElement a)
    {
        if (method=="ping") return new {protocol=4,engine="csharp",transport="local"};
        dynamic app=Rot.SolidWorks();
        if (method=="status") return new {connected=true,backend="solidworks",engine="csharp",revision=(string)app.RevisionNumber(),protocol=4,part_template_configured=File.Exists(DefaultTemplate((object)app,false)),assembly_template_configured=File.Exists(DefaultTemplate((object)app,true))};
        if (method=="active") return Identity((object)Active(app));
        if (method=="open_model") return Open(app,a);
        if (method=="create_profile") return CreateProfile(app,a);
        if (method=="dependencies") return Dependencies(app,a);
        if (method=="copy_document") return CopyDocument(app,a);
        if (method=="create_assembly") return CreateAssembly(app,a);
        if (method=="add_components") return InsertComponents(app,a);
        if (method=="move_component") return MoveComponent(app,a);
        if (method=="set_component_suppressed") return SetComponentSuppressed(app,a);
        if (method=="save_assembly") return SaveAssembly(app,a);
        if (method=="get_part_material") return GetPartMaterial(app,a);
        if (method=="set_part_material") return SetPartMaterial(app,a);
        if (method=="list_part_edges") return ListPartEdges(app,a);
        if (method=="add_fillet") return AddEdgeFeature(app,a,false);
        if (method=="add_chamfer") return AddEdgeFeature(app,a,true);
        if (method=="add_loft") return AddProfileFeature(app,a,false);
        if (method=="add_sweep") return AddProfileFeature(app,a,true);
        if (method=="shape_metrics") return ShapeMetrics(app,a);
        if (method=="list_motion_plots") return MotionPlot(app,a,false);
        if (method=="export_motion_plot") return MotionPlot(app,a,true);
        if (method=="list_mates") return ListMates(app,a);
        if (method=="list_mate_references") return ListMateReferences(app,a);
        if (method=="add_mate") return AddMate(app,a);
        if (method=="rotate_component") return RotateComponent(app,a);
        if (method=="replace_component") return ReplaceComponent(app,a);
        if (method=="check_interference") return CheckInterference(app,a);
        if (method=="check_collision_path") return CheckCollisionPath(app,a);
        if (method=="get_component_color") return GetComponentColor(app,a);
        if (method=="set_component_color") return SetComponentColor(app,a);
        if (method=="get_bom") return BomSnapshot(app,a);
        if (method=="insert_bom_table") return InsertBomTable(app,a);
        if (method=="list_motion_studies") return ListMotionStudies(app,a);
        if (method=="create_motion_animation") return CreateMotionAnimation(app,a);
        if (method=="calculate_motion_study") return CalculateMotionStudy(app,a);
        if (method=="export_motion_video") return ExportMotionVideo(app,a);
        // Explicit allowlist; no reflection, arbitrary macro, or shell execution.
        var writes=new HashSet<string>{"set_dimension","rebuild","save","switch_configuration"};
        if (writes.Contains(method)) RequireWrite();
        if (method=="export") RequireWrite();
        dynamic doc=Active(app,Str(a,"path"),part:method=="set_dimension"||method=="save"||method=="get_dimension",write:writes.Contains(method));
        if (writes.Contains(method) && DocCode((string)doc.GetPathName())==3) throw new InvalidOperationException("Part or assembly required");
        // Do not operate on content whose loaded references are outside the workspace.
        // Component listing itself reports unavailable references without opening them.
        if(method!="components" && method!="configuration_names")
        {
            if(DocCode((string)doc.GetPathName())==2) CheckAssemblyReferences((object)doc);
            else RequireLocal(ParseDependencies((object?)doc.GetDependencies2(true,false,false)));
        }
        int Limit() { int n=a.GetProperty("limit").GetInt32(); if(n<1||n>1000)throw new ArgumentException("limit must be 1..1000"); return n; }
        switch(method)
        {
            case "features": return ListFeatures(doc,Limit());
            case "dimensions": return ListDimensions(doc,Limit());
            case "configuration_names": return new {names=AsArray((object?)doc.GetConfigurationNames()).Select(x=>Convert.ToString(x)).ToArray(),active=ActiveConfig(doc)};
            case "switch_configuration":
                if(DocCode((string)doc.GetPathName())==2) RequireLocal(DiskDependencies((object)app,(string)doc.GetPathName()));
                return SwitchConfig(doc,Str(a,"name"));
            case "components":
                if (DocCode((string)doc.GetPathName())!=2) throw new InvalidOperationException("Assembly required");
                return ListAssemblyComponents(doc,Limit(),a.TryGetProperty("offset",out var off)?off.GetInt32():0,
                    a.TryGetProperty("top_level_only",out var top)&&top.GetBoolean());
            case "mass":
                if(DocCode((string)doc.GetPathName())==3)throw new InvalidOperationException("Part or assembly required");
                return Mass(doc);
            case "get_dimension":
                string name=Str(a,"name"); dynamic d=Dimension(doc,name);
                return new {name,value_si=(double)d.SystemValue,read_only=(bool)d.ReadOnly};
            case "set_dimension": return ChangeDimension(doc,Str(a,"name"),Num(a,"value_si"));
            case "rebuild":
                if (!(bool)doc.EditRebuild3()) throw new InvalidOperationException("Rebuild failed");
                return new {rebuilt=true};
            case "save":
                int errors=0,warnings=0;
                if (!(bool)doc.Save3(1,ref errors,ref warnings)||errors!=0) throw new IOException($"Save3 failed {errors}/{warnings}");
                return new {saved=true,path=(string)doc.GetPathName(),warnings};
            case "export":
                string outPath=Within(Str(a,"target"),fresh:true,extensions:new[]{".step",".stp",".stl",".pdf"});
                if ((Path.GetExtension(outPath).ToLowerInvariant()==".pdf")!=(DocCode((string)doc.GetPathName())==3))
                    throw new InvalidOperationException("PDF requires drawing; STEP/STL requires part or assembly.");
                return SaveAs(doc,outPath);
            default: throw new ArgumentException("Unknown operation: "+method);
        }
    }
    public string Handle(string request)
    {
        long id=-1;
        try
        {
            using var parsed=JsonDocument.Parse(request);
            var root=parsed.RootElement; id=root.GetProperty("id").GetInt64();
            var result=Execute(Str(root,"method"),root.GetProperty("args"));
            return JsonSerializer.Serialize(new {id,ok=true,result});
        }
        catch(Exception ex)
        {
            return JsonSerializer.Serialize(new {id,ok=false,error=ex.Message,type=ex.GetType().Name});
        }
    }
}
