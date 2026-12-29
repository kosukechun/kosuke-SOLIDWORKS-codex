using System.Text.Json;

namespace Kosuke.Cad;

internal sealed partial class CadBridge
{
    private static readonly string[] NativeModels = { ".sldprt", ".sldasm" };
    private static bool SamePath(string a, string b) =>
        string.Equals(Path.GetFullPath(a), Path.GetFullPath(b), StringComparison.OrdinalIgnoreCase);

    // API returns pairs [name, full path]. Unavailable paths are not returned to the AI.
    private sealed record Dependency(string? path, string state);
    private Dependency[] ParseDependencies(object? raw)
    {
        if (raw is null) return Array.Empty<Dependency>();
        if (raw is not Array) throw new InvalidOperationException("Unexpected SOLIDWORKS dependency response");
        var items = AsArray(raw);
        if ((items.Length & 1) != 0) throw new InvalidOperationException("Malformed SOLIDWORKS dependency response");
        var rows = new List<Dependency>();
        for (int i = 1; i < items.Length; i += 2)
        {
            string path = Convert.ToString(items[i]) ?? "";
            if (!Path.IsPathFullyQualified(path))
            {
                rows.Add(new(null, "unresolved")); continue;
            }
            try
            {
                string approved = Within(path);
                rows.Add(File.Exists(approved) ? new(approved, "local") : new(approved, "missing"));
            }
            catch { rows.Add(new(null, "outside_or_linked")); }
        }
        return rows.ToArray();
    }
    private Dependency[] DiskDependencies(dynamic app, string path)
        => ParseDependencies((object?)app.GetDocumentDependencies2(path, true, false, false));
    private void RequireLocal(Dependency[] rows)
    {
        if (rows.Any(x => x.state != "local"))
            throw new InvalidOperationException("Missing, outside-workspace or unresolved references. Prepare an approved independent Pack and Go copy first.");
    }
    private object Dependencies(dynamic app, JsonElement a)
    {
        string path = Within(Str(a,"path"), exists:true, extensions:new[]{".sldprt",".sldasm",".slddrw"});
        var rows = DiskDependencies((object)app,path);
        return new { path, dependencies=rows.Take(1000).ToArray(), count=rows.Length,
            truncated=rows.Length>1000, all_reported_local=rows.All(x=>x.state=="local"),
            scope="Saved references reported by SOLIDWORKS, including traversed dependencies; not a sandbox or proof of independence" };
    }

    private string LocalComponentPath(dynamic component)
    {
        // A virtual, suppressed, lightweight or unresolved reference may not have a live document.
        // Writes only accept ordinary external files in the approved workspace.
        string stored=(string)component.GetPathName();
        if (!Path.IsPathFullyQualified(stored)) throw new InvalidOperationException("Unresolved component path");
        string path=Within(stored,exists:true,extensions:NativeModels);
        dynamic? loaded=component.GetModelDoc2();
        if (loaded is not null)
        {
            string actual=Within((string)loaded.GetPathName(),exists:true,extensions:NativeModels);
            if(!SamePath(path,actual)) throw new InvalidOperationException("Loaded component differs from referenced file");
        }
        return path;
    }
    private object[] AssemblyComponents(dynamic doc, bool topOnly)
    {
        object? raw=doc.GetComponents(topOnly);
        if (raw is not null && raw is not Array)
            throw new InvalidOperationException("Unexpected component response");
        return AsArray(raw);
    }
    private void CheckAssemblyReferences(dynamic doc, bool requireClean=false)
    {
        RequireLocal(ParseDependencies((object?)doc.GetDependencies2(true,false,false)));
        foreach (var o in AssemblyComponents((object)doc,false))
        {
            dynamic c=o;
            _=LocalComponentPath((object)c);
            if (requireClean)
            {
                dynamic? loaded=c.GetModelDoc2();
                if (loaded is not null && (bool)loaded.GetSaveFlag())
                    throw new InvalidOperationException("A referenced model has unsaved changes; save approved parts separately or discard changes manually before assembly save.");
            }
        }
    }
    private dynamic WritableAssembly(dynamic app, JsonElement a)
    {
        RequireWrite();
        string path=Within(Str(a,"path"),exists:true,extensions:new[]{".sldasm"});
        dynamic doc=Active((object)app,path,write:true);
        RequireLocal(DiskDependencies((object)app,path));
        if(ActiveConfig((object)doc)!=Str(a,"configuration"))
            throw new InvalidOperationException("Active assembly configuration differs from expected");
        CheckAssemblyReferences((object)doc);
        return doc;
    }

    private object CopyDocument(dynamic app, JsonElement a)
    {
        RequireWrite();
        string source=Within(Str(a,"path"),exists:true,extensions:NativeModels);
        string target=Within(Str(a,"target"),fresh:true,extensions:new[]{Path.GetExtension(source).ToLowerInvariant()});
        if(!SamePath(Path.GetDirectoryName(source)!,Path.GetDirectoryName(target)!))
            throw new InvalidOperationException("Copy must be in same folder; use Pack and Go for independent references");
        RequireLocal(DiskDependencies((object)app,source));
        // Copy only saved bytes: never SaveAs an active source, never rewrite references.
        File.Copy(source,target,overwrite:false);
        if(!File.Exists(target) || new FileInfo(target).Length!=new FileInfo(source).Length)
            throw new IOException("Copy verification failed; inspect output");
        RequireLocal(DiskDependencies((object)app,target));
        return new {source,path=target,copied=true,shared_references=true,unsaved_changes_included=false,
            note="Only the saved document was copied. Referenced files were NOT copied or relinked. Use Pack and Go for independent edits."};
    }
    private object CreateAssembly(dynamic app, JsonElement a)
    {
        RequireWrite();
        string target=Within(Str(a,"path"),fresh:true,extensions:new[]{".sldasm"});
        string template=DefaultTemplate((object)app,true)??"";
        if(!File.Exists(template)||Path.GetExtension(template).ToLowerInvariant()!=".asmdot")
            throw new ArgumentException("Set SWBRIDGE_ASSEMBLY_TEMPLATE to a blank .asmdot");
        dynamic? doc=app.NewDocument(template,0,0.0,0.0);
        if(doc is null) throw new InvalidOperationException("New assembly failed");
        try
        {
            if(AssemblyComponents((object)doc,false).Length!=0)
                throw new InvalidOperationException("Assembly template is not empty");
            RequireLocal(ParseDependencies((object?)doc.GetDependencies2(true,false,false)));
            var result=SaveAs((object)doc,target);
            if(!SamePath((string)doc.GetPathName(),target))
                throw new InvalidOperationException("Saved assembly document path differs");
            result["type"]="assembly";
            result["configuration"]=ActiveConfig((object)doc);
            result["component_count"]=0;
            return result;
        }
        catch(Exception ex)
        {
            throw new InvalidOperationException("Assembly creation failed; inspect the new document and any partial file; do not retry blindly: "+ex.Message,ex);
        }
    }

    private static double[] Transform(dynamic c)
    {
        dynamic? transform=c.Transform2;
        if(transform is null) throw new InvalidOperationException("Component transform unavailable");
        double[] data=AsArray((object?)transform.ArrayData).Select(v=>Convert.ToDouble(v)).ToArray();
        if(data.Length!=16 || data.Any(v=>!double.IsFinite(v)))
            throw new InvalidOperationException("Invalid component transform");
        return data;
    }
    private static double Millimetres(JsonElement a,string name)
    {
        double v=Num(a,name);
        if(Math.Abs(v)>1e6) throw new ArgumentException("Position must be within +/- 1000000 mm");
        return v/1000.0;
    }
    private static double[] Placement(JsonElement a) => new double[]{
        1,0,0,0,1,0,0,0,1, Millimetres(a,"x_mm"),Millimetres(a,"y_mm"),Millimetres(a,"z_mm"),1,0,0,0
    };
    // Absolute translation in m up to 1 micrometre; rotation/scale checked separately.
    private static bool MatchesTransform(double[] actual,double[] expected)
    {
        for(int i=0;i<13;i++)
            if(Math.Abs(actual[i]-expected[i])>(i>=9&&i<=11?1e-6:1e-8)) return false;
        return true;
    }
    private static double[] ToPosition(double[] data) => new[]{data[9]*1000,data[10]*1000,data[11]*1000};

    private Dictionary<string,object?> ComponentInfo(dynamic c, bool topLevel)
    {
        var row=new Dictionary<string,object?>{
            ["name"]=(string)c.Name2, ["top_level"]=topLevel, ["path"]=null, ["reference_state"]="unavailable",
            ["configuration"]=null, ["fixed"]=null, ["suppression_state"]=null, ["position_mm"]=null,
            ["rotation_matrix"]=null, ["mate_count"]=null
        };
        try
        {
            row["path"]=LocalComponentPath((object)c);
            row["reference_state"]="local";
        }
        catch { row["reference_state"]="missing_outside_virtual_or_unresolved"; return row; }
        try { row["configuration"]=(string)c.ReferencedConfiguration; } catch { }
        try { row["suppression_state"]=(int)c.GetSuppression2(); } catch { }
        if(topLevel)
        {
            try { row["fixed"]=(bool)c.IsFixed(); } catch { }
            try
            {
                if(row["suppression_state"] is int state && (state==2||state==3))
                {
                    object? mates=c.GetMates();
                    if(mates is null||mates is Array) row["mate_count"]=AsArray(mates).Length;
                }
            }
            catch { }
        }
        try
        {
            var t=Transform((object)c);
            row["position_mm"]=ToPosition(t);
            row["rotation_matrix"]=t.Take(9).ToArray();
        }
        catch { }
        return row;
    }
    private object ListAssemblyComponents(dynamic doc,int limit,int offset,bool topLevelOnly)
    {
        var top=AssemblyComponents((object)doc,true).Select(o=>(string)((dynamic)o).Name2).ToHashSet();
        if(offset<0||offset>1000000) throw new ArgumentException("Invalid offset");
        var all=AssemblyComponents((object)doc,topLevelOnly).OrderBy(o=>(string)((dynamic)o).Name2,StringComparer.Ordinal).ToArray();
        return new {components=all.Skip(offset).Take(limit).Select(o=>ComponentInfo(o,top.Contains((string)((dynamic)o).Name2))).ToArray(),
            count=all.Length,truncated=all.Length>offset+limit,offset,top_level_only=topLevelOnly,configuration=ActiveConfig((object)doc),
            note="Positions refer to assembly coordinates when available. Nested fixed/mate state not asserted. Null means unavailable."};
    }

    private object InsertComponents(dynamic app, JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        string path=(string)doc.GetPathName();
        string config=Str(a,"configuration");
        var entries=a.GetProperty("components").EnumerateArray().ToArray();
        if(entries.Length<1||entries.Length>50) throw new ArgumentException("1..50 components required");
        var paths=new List<string>(); var matrices=new List<double[]>();
        // Preflight every source before changing any component. Detect self and indirect cycles.
        foreach(var e in entries)
        {
            string source=Within(Str(e,"path"),exists:true,extensions:NativeModels);
            if(SamePath(source,path)) throw new InvalidOperationException("Cannot insert assembly into itself");
            var refs=DiskDependencies((object)app,source);
            RequireLocal(refs);
            if(refs.Any(d=>d.path is not null&&SamePath(d.path,path)))
                throw new InvalidOperationException("Circular assembly reference");
            foreach(string candidate in refs.Where(d=>d.path is not null && NativeModels.Contains(Path.GetExtension(d.path).ToLowerInvariant())).Select(d=>d.path!).Append(source).Distinct(StringComparer.OrdinalIgnoreCase))
            {
                dynamic? loaded=app.GetOpenDocumentByName(candidate);
                if(loaded is not null && (bool)loaded.GetSaveFlag())
                    throw new InvalidOperationException("Source or source reference has unsaved changes; save approved source separately first");
            }
            paths.Add(source); matrices.Add(Placement(e));
        }
        // AddComponents3 uses full filenames and flattened 16-element transforms;
        // unlike AddComponent5, its translation is not bounding-box based.
        var before=AssemblyComponents((object)doc,true).Select(o=>(string)((dynamic)o).Name2).ToHashSet();
        try
        {
            object[] added=AsArray((object?)doc.AddComponents3(paths.ToArray(),matrices.SelectMany(x=>x).ToArray(),
                                                          Enumerable.Repeat("",paths.Count).ToArray()));
            if(added.Length!=paths.Count || added.Any(x=>x is null))
                throw new InvalidOperationException("SOLIDWORKS returned incomplete insertion");
            if(!(bool)doc.EditRebuild3()||ActiveConfig((object)doc)!=config)
                throw new InvalidOperationException("Assembly rebuild/configuration verification failed");
            var after=AssemblyComponents((object)doc,true);
            var fresh=after.Where(o=>!before.Contains((string)((dynamic)o).Name2)).ToList();
            if(fresh.Count!=paths.Count||after.Length!=before.Count+paths.Count)
                throw new InvalidOperationException("Unexpected top-level component count");
            CheckAssemblyReferences((object)doc);
            // Match by real source path and actual transform, including duplicate instances.
            var verified=new List<Dictionary<string,object?>>();
            for(int i=0;i<paths.Count;i++)
            {
                int j=fresh.FindIndex(o=>SamePath(LocalComponentPath(o),paths[i])&&MatchesTransform(Transform(o),matrices[i]));
                if(j<0) throw new InvalidOperationException("Inserted component path or transform does not match request");
                verified.Add(ComponentInfo(fresh[j],true)); fresh.RemoveAt(j);
            }
            doc.GraphicsRedraw2();
            return new {path,configuration=config,added=verified,added_count=verified.Count,rebuilt=true,saved=false,
                note="No mates added; check fix/floating state and interference before saving."};
        }
        catch(Exception ex)
        {
            throw new InvalidOperationException("Insertion may have partially changed the active assembly. NOT saved by this command; inspect in SOLIDWORKS before any retry/save. "+ex.Message,ex);
        }
    }

    private object MoveComponent(dynamic app, JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        string name=Str(a,"name"), config=Str(a,"configuration");
        var matches=AssemblyComponents((object)doc,true).Where(o=>(string)((dynamic)o).Name2==name).ToArray();
        if(matches.Length!=1) throw new InvalidOperationException("Exact top-level component instance name required");
        dynamic c=matches[0];
        _=LocalComponentPath((object)c);
        int suppression=(int)c.GetSuppression2();
        if(suppression!=2 && suppression!=3)
            throw new InvalidOperationException("Resolve the component manually before moving");
        if((bool)c.IsFixed()) throw new InvalidOperationException("Fixed component; float it manually if appropriate");
        object? mates=c.GetMates();
        if(mates is not null && (mates is not Array || AsArray(mates).Length!=0))
            throw new InvalidOperationException("Mated component: move/modify mates manually");
        double[] old=Transform((object)c), desired=(double[])old.Clone();
        desired[9]=Millimetres(a,"x_mm"); desired[10]=Millimetres(a,"y_mm"); desired[11]=Millimetres(a,"z_mm");
        dynamic math=app.GetMathUtility();
        try
        {
            c.Transform2=math.CreateTransform(desired);
            if(!(bool)doc.EditRebuild3()||ActiveConfig((object)doc)!=config||!MatchesTransform(Transform((object)c),desired))
                throw new InvalidOperationException("Requested transform not achieved after rebuild");
            doc.UpdateBox(); doc.GraphicsRedraw2();
            return new {name,configuration=config,previous_position_mm=ToPosition(old),position_mm=ToPosition(Transform((object)c)),rebuilt=true,saved=false};
        }
        catch(Exception ex)
        {
            bool restored=false;
            try
            {
                if(ActiveConfig((object)doc)==config)
                {
                    c.Transform2=math.CreateTransform(old);
                    restored=(bool)doc.EditRebuild3()&&MatchesTransform(Transform((object)c),old);
                }
            }
            catch { }
            throw new InvalidOperationException($"Move failed; rollback verified={restored}. Inspect assembly, do not save blindly.",ex);
        }
    }
    private object SetComponentSuppressed(dynamic app, JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        string name=Str(a,"name"), config=Str(a,"configuration");
        var matches=AssemblyComponents((object)doc,true).Where(o=>(string)((dynamic)o).Name2==name).ToArray();
        if(matches.Length!=1) throw new InvalidOperationException("Exact top-level component instance name required");
        dynamic c=matches[0];
        if(DocCode(LocalComponentPath((object)c))!=1)
            throw new InvalidOperationException("Suppression tool supports external top-level parts only");
        int old=(int)c.GetSuppression2();
        bool suppress=a.GetProperty("suppressed").GetBoolean();
        if(old!=0&&old!=2&&old!=3)
            throw new InvalidOperationException("Resolve lightweight component manually before editing suppression");
        if((old==0)==suppress) return new {name,configuration=config,suppressed=suppress,state=old,changed=false,saved=false};
        int target=suppress?0:2;
        try
        {
            int result=(int)c.SetSuppression2(target);
            if(result!=2||!(bool)doc.EditRebuild3()||ActiveConfig((object)doc)!=config)
                throw new InvalidOperationException($"Suppression/rebuild failed code={result}");
            int actual=(int)c.GetSuppression2();
            if(suppress?actual!=0:(actual!=2&&actual!=3))
                throw new InvalidOperationException("Suppression state differs");
            CheckAssemblyReferences((object)doc);
            return new {name,configuration=config,suppressed=suppress,state=actual,changed=true,rebuilt=true,saved=false,
                note="Mates and dependent features may be affected; inspect assembly before save."};
        }
        catch(Exception ex)
        {
            bool restored=false;
            try
            {
                if(ActiveConfig((object)doc)==config)
                {
                    if((int)c.GetSuppression2()!=old) c.SetSuppression2(old);
                    restored=(bool)doc.EditRebuild3()&&(int)c.GetSuppression2()==old;
                }
            }
            catch { }
            throw new InvalidOperationException($"Suppression failed; original state verified={restored}; dependent mate state not guaranteed. Inspect before saving.",ex);
        }
    }
    private object SaveAssembly(dynamic app, JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        CheckAssemblyReferences((object)doc,requireClean:true);
        string path=(string)doc.GetPathName();
        int errors=0,warnings=0;
        // Silent only, explicitly do not set SaveReferenced.
        if(!(bool)doc.Save3(1,ref errors,ref warnings)||errors!=0||!File.Exists(path)||new FileInfo(path).Length==0)
            throw new IOException($"Assembly Save3 failed errors={errors}, warnings={warnings}; inspect file.");
        return new {path,saved=true,warnings,configuration=ActiveConfig((object)doc),save_referenced_requested=false};
    }
}
