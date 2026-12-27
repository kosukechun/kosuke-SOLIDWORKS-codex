using System.Text.Json;

namespace Kosuke.Cad;

internal sealed partial class CadBridge
{
    private dynamic ReadAssembly(dynamic app, JsonElement a)
    {
        string path=Within(Str(a,"path"),exists:true,extensions:new[]{".sldasm"});
        dynamic doc=Active((object)app,path);
        RequireLocal(DiskDependencies((object)app,path));
        if(ActiveConfig((object)doc)!=Str(a,"configuration"))
            throw new InvalidOperationException("Active configuration differs from expected");
        CheckAssemblyReferences((object)doc);
        return doc;
    }
    private dynamic ExactComponent(dynamic doc,string name,bool top=true,bool resolved=true)
    {
        var matches=AssemblyComponents((object)doc,top).Where(o=>(string)((dynamic)o).Name2==name).ToArray();
        if(matches.Length!=1) throw new InvalidOperationException("Exact unique component instance name required");
        dynamic c=matches[0];
        _=LocalComponentPath((object)c);
        if(resolved && ((int)c.GetSuppression2() is not (2 or 3) || c.GetModelDoc2() is null))
            throw new InvalidOperationException("Resolve the component manually first");
        return c;
    }
    private static void VerifyConfiguration(dynamic doc,JsonElement a)
    {
        if(ActiveConfig((object)doc)!=Str(a,"configuration") ||
           !SamePath((string)doc.GetPathName(),Str(a,"path")))
            throw new InvalidOperationException("Active document/configuration changed; inspect before saving");
    }
    // For operations requiring complete geometry: suppressed items are excluded, lightweight
    // and unresolved items are refused, not interpreted as empty.
    private object[] ResolvedComponents(dynamic doc)
    {
        var result=new List<object>();
        foreach(object o in AssemblyComponents((object)doc,false))
        {
            dynamic c=o;
            int state=(int)c.GetSuppression2();
            if(state==0) continue;
            if(state is not (2 or 3) || c.GetModelDoc2() is null)
                throw new InvalidOperationException("Resolve every non-suppressed component before geometry inspection");
            result.Add(o);
        }
        return result.ToArray();
    }
    private static object[] CheckedArray(object? raw)
    {
        if(raw is not null && raw is not Array)throw new InvalidOperationException("Unexpected CAD array response");
        return AsArray(raw);
    }
    private static string[] MateNames(dynamic doc)
    {
        var names=new List<string>();
        foreach(object o in Features((object)doc))
        {
            dynamic f=o;
            if((string)f.GetTypeName2()!="MateGroup") continue;
            dynamic? sub=f.GetFirstSubFeature();
            int count=0;
            while(sub is not null)
            {
                if(++count>10000) throw new InvalidOperationException("Mate list exceeds safety limit");
                names.Add((string)sub.Name);
                sub=sub.GetNextSubFeature();
            }
        }
        return names.ToArray();
    }
    private object ListMates(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        var names=MateNames((object)doc);
        return new {configuration=ActiveConfig((object)doc),mate_features=names,count=names.Length,
            note="Root MateGroup subfeature names; inspect mate folders, suppression and solver errors in SOLIDWORKS."};
    }
    private object ListMateReferences(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        string name=Str(a,"name");
        dynamic c=ExactComponent((object)doc,name);
        int limit=a.GetProperty("limit").GetInt32();
        if(limit is <1 or >1000) throw new ArgumentException("limit must be 1..1000");
        var rows=new List<object>();
        dynamic? f=c.FirstFeature();
        int scan=0;
        while(f is not null)
        {
            if(++scan>10000) throw new InvalidOperationException("Feature list too large");
            string type=(string)f.GetTypeName2();
            if(type=="RefPlane"||type=="RefAxis")
                rows.Add(new{component_name=name,kind=type=="RefPlane"?"plane":"axis",reference=(string)f.Name});
            f=f.GetNextFeature();
        }
        if(a.GetProperty("include_faces").GetBoolean())
        {
            if(DocCode(LocalComponentPath((object)c))!=1)
                throw new InvalidOperationException("Face discovery supports top-level external parts; use planes/axes for subassemblies");
            object bodyInfo;
            object[] bodies=AsArray((object?)c.GetBodies3(0,out bodyInfo));
            foreach(object body in bodies)
            {
                dynamic b=body;
                foreach(object face in AsArray((object?)b.GetFaces()))
                {
                    dynamic entity=face;
                    dynamic surface=entity.GetSurface();
                    string type=(bool)surface.IsPlane()?"planar":(bool)surface.IsCylinder()?"cylindrical":"other";
                    if(type=="other") continue;
                    // IDs are assembly-context persistent references. Never guess a face by index.
                    object? raw=doc.Extension.GetPersistReference3(entity);
                    if(raw is not Array) continue;
                    byte[] bytes=AsArray(raw).Select(Convert.ToByte).ToArray();
                    if(bytes.Length==0) continue;
                    double area=(double)entity.GetArea();
                    if(!double.IsFinite(area)) continue;
                    rows.Add(new{component_name=name,kind="face",reference=Convert.ToBase64String(bytes),surface=type,area_mm2=area*1e6});
                    if(rows.Count>10000) throw new InvalidOperationException("Too many mate references");
                }
            }
        }
        return new {component_name=name,references=rows.Take(limit).ToArray(),count=rows.Count,truncated=rows.Count>limit,
            note="Confirm the intended reference in the UI; area alone does not identify a face. Face IDs can become stale after geometry changes."};
    }
    private void SelectMateReference(dynamic doc,JsonElement item,bool append)
    {
        string name=Str(item,"component_name"),kind=Str(item,"kind"),reference=Str(item,"reference");
        dynamic c=ExactComponent((object)doc,name);
        bool selected;
        if(kind=="plane"||kind=="axis")
        {
            dynamic? f=c.FeatureByName(reference);
            if(f is null || (string)f.GetTypeName2()!=(kind=="plane"?"RefPlane":"RefAxis"))
                throw new InvalidOperationException("Named reference plane/axis not found");
            selected=(bool)f.Select2(append,1);
        }
        else if(kind=="face")
        {
            byte[] bytes=Convert.FromBase64String(reference);
            if(bytes.Length is <1 or >8192) throw new ArgumentException("Invalid persistent reference length");
            int state=0;
            dynamic? face=doc.Extension.GetObjectByPersistReference3(bytes,out state);
            if(face is null||state!=0) throw new InvalidOperationException("Stale face reference; list references again");
            dynamic? surface=face.GetSurface();
            if(surface is null || (!(bool)surface.IsPlane()&&!(bool)surface.IsCylinder()))
                throw new InvalidOperationException("Expected planar or cylindrical face");
            dynamic data=doc.SelectionManager.CreateSelectData();
            data.Mark=1;
            selected=(bool)face.Select4(append,data);
        }
        else throw new ArgumentException("Unknown reference type");
        if(!selected) throw new InvalidOperationException("Reference selection failed");
        int index=(int)doc.SelectionManager.GetSelectedObjectCount2(1);
        if(index!=(append?2:1)) throw new InvalidOperationException("Unexpected selection count");
        dynamic? owner=doc.SelectionManager.GetSelectedObjectsComponent4(index,1);
        if(owner is null||(string)owner.Name2!=name)
            throw new InvalidOperationException("Selected reference is not owned by requested component");
    }
    private object AddMate(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        var first=a.GetProperty("first"); var second=a.GetProperty("second");
        if(Str(first,"component_name")==Str(second,"component_name"))
            throw new ArgumentException("Mate requires two distinct component instances");
        int type=Str(a,"mate_type") switch {"coincident"=>0,"concentric"=>1,"perpendicular"=>2,"parallel"=>3,"tangent"=>4,"distance"=>5,"angle"=>6,_=>throw new ArgumentException("Unsupported mate")};
        int align=Str(a,"alignment") switch {"aligned"=>0,"anti_aligned"=>1,"closest"=>2,_=>throw new ArgumentException("Invalid alignment")};
        double dist=Num(a,"distance_mm")/1000, angle=Num(a,"angle_deg")*Math.PI/180;
        bool flip=a.GetProperty("flip").GetBoolean(),lockRotation=a.GetProperty("lock_rotation").GetBoolean();
        if(dist<0||dist>1000||angle<0||angle>Math.PI||(type!=5&&dist!=0)||(type!=6&&angle!=0)||(type!=1&&lockRotation))
            throw new ArgumentException("Invalid mate distance, angle or lock_rotation");
        var before=MateNames((object)doc).ToHashSet(StringComparer.Ordinal);
        bool attempted=false;
        try
        {
            doc.ClearSelection2(true);
            SelectMateReference((object)doc,first,false);
            SelectMateReference((object)doc,second,true);
            int status=0;
            attempted=true;
            dynamic? mate=doc.AddMate5(type,align,flip,dist,dist,dist,1.0,1.0,angle,angle,angle,false,lockRotation,0,out status);
            if(mate is null||status!=1||(int)mate.Type!=type)
                throw new InvalidOperationException($"AddMate5 status={status}");
            doc.ClearSelection2(true);
            bool rebuilt=(bool)doc.EditRebuild3();
            VerifyConfiguration((object)doc,a);
            var added=MateNames((object)doc).Where(n=>!before.Contains(n)).ToArray();
            if(!rebuilt||added.Length!=1) throw new InvalidOperationException("Mate tree or rebuild verification failed");
            return new {mate_feature=added[0],mate_type=Str(a,"mate_type"),status,rebuilt,saved=false,
                note="Verify solver state/remaining degrees of freedom in SOLIDWORKS. No automatic geometric intent inference."};
        }
        catch(Exception ex) when(attempted)
        {throw new InvalidOperationException("Mate may have changed assembly. NOT saved; inspect mate tree before retry/save. "+ex.Message,ex);}
        finally {doc.ClearSelection2(true);}
    }
    private object RotateComponent(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        string name=Str(a,"name");
        dynamic c=ExactComponent((object)doc,name);
        if((bool)c.IsFixed()||CheckedArray((object?)c.GetMates()).Length!=0)
            throw new InvalidOperationException("Rotation requires free, unmated component");
        double[] old=Transform((object)c);
        double degrees=Num(a,"angle_deg");
        if(Math.Abs(degrees)>360) throw new ArgumentException("Angle limited to +/-360 degrees");
        double[] desired=RotationAboutOrigin(old,Str(a,"axis"),degrees);
        dynamic math=app.GetMathUtility();
        try
        {
            c.Transform2=math.CreateTransform(desired);
            if(!(bool)doc.EditRebuild3()||!MatchesTransform(Transform((object)c),desired))
                throw new InvalidOperationException("Requested rotation not achieved");
            VerifyConfiguration((object)doc,a);
            doc.UpdateBox();doc.GraphicsRedraw2();
            return new {name,angle_deg=degrees,axis=Str(a,"axis"),position_mm=ToPosition(desired),rotation_matrix=desired.Take(9).ToArray(),rebuilt=true,saved=false};
        }
        catch(Exception ex)
        {
            bool restored=false;
            try {VerifyConfiguration((object)doc,a);c.Transform2=math.CreateTransform(old);restored=(bool)doc.EditRebuild3()&&MatchesTransform(Transform((object)c),old);}catch{}
            throw new InvalidOperationException($"Rotation failure; rollback verified={restored}; inspect before saving",ex);
        }
    }
    // SW MathTransform stores a row-vector rotation, translation in metres, and scale.
    private static double[] RotationAboutOrigin(double[] old,string axis,double degrees)
    {
        double t=degrees*Math.PI/180, c=Math.Cos(t),s=Math.Sin(t);
        double[] r=axis switch {"x"=>new[]{1d,0,0,0,c,s,0,-s,c},"y"=>new[]{c,0,-s,0,1d,0,s,0,c},"z"=>new[]{c,s,0,-s,c,0,0,0,1d},_=>throw new ArgumentException("Invalid axis")};
        var result=(double[])old.Clone();
        for(int i=0;i<3;i++)for(int j=0;j<3;j++)
            result[3*i+j]=old[3*i]*r[j]+old[3*i+1]*r[3+j]+old[3*i+2]*r[6+j];
        return result;
    }
    private object ReplaceComponent(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        CheckAssemblyReferences((object)doc,requireClean:true);
        string name=Str(a,"name"),target=Within(Str(a,"target"),exists:true,extensions:NativeModels);
        dynamic c=ExactComponent((object)doc,name);
        string old=LocalComponentPath((object)c);
        string config=Str(a,"replacement_configuration");
        if(DocCode(old)!=DocCode(target)||SamePath(old,target)||Path.GetFileName(old).Equals(Path.GetFileName(target),StringComparison.OrdinalIgnoreCase))
            throw new ArgumentException("Replacement must be same CAD type with a different filename");
        var refs=DiskDependencies((object)app,target);RequireLocal(refs);
        string assembly=(string)doc.GetPathName();
        if(SamePath(target,assembly)||refs.Any(x=>x.path is not null&&SamePath(x.path,assembly)))
            throw new InvalidOperationException("Circular assembly reference");
        foreach(string source in refs.Where(x=>x.path is not null&&NativeModels.Contains(Path.GetExtension(x.path).ToLowerInvariant())).Select(x=>x.path!).Append(target))
        {
            dynamic? loaded=app.GetOpenDocumentByName(source);
            if(loaded is not null&&(bool)loaded.GetSaveFlag()) throw new InvalidOperationException("Replacement or referenced source has unsaved changes");
        }
        bool reattach=a.GetProperty("reattach_mates").GetBoolean();
        if(!reattach&&CheckedArray((object?)c.GetMates()).Length>0)
            throw new InvalidOperationException("Mated part requires explicit reattach_mates=true");
        var before=AssemblyComponents((object)doc,true);
        int oldCount=before.Count(o=>SamePath(LocalComponentPath(o),old));
        int targetCount=before.Count(o=>SamePath(LocalComponentPath(o),target));
        int targetConfigCount=before.Count(o=>SamePath(LocalComponentPath(o),target)&&(string)((dynamic)o).ReferencedConfiguration==config);
        var matesBefore=MateNames((object)doc);
        bool attempted=false;
        try
        {
            doc.ClearSelection2(true);
            if(!(bool)c.Select4(false,null,false)||(int)doc.SelectionManager.GetSelectedObjectCount2(-1)!=1)
                throw new InvalidOperationException("Replacement selection failed");
            attempted=true;
            if(!(bool)doc.ReplaceComponents2(target,config,false,1,reattach)) throw new InvalidOperationException("ReplaceComponents2 returned false");
            doc.ClearSelection2(true);
            bool rebuilt=(bool)doc.EditRebuild3(); VerifyConfiguration((object)doc,a);
            var after=AssemblyComponents((object)doc,true);
            if(!rebuilt||after.Length!=before.Length||after.Count(o=>SamePath(LocalComponentPath(o),old))!=oldCount-1||
               after.Count(o=>SamePath(LocalComponentPath(o),target))!=targetCount+1||
               after.Count(o=>SamePath(LocalComponentPath(o),target)&&(string)((dynamic)o).ReferencedConfiguration==config)!=targetConfigCount+1)
                throw new InvalidOperationException("Replacement count/path/configuration verification failed");
            CheckAssemblyReferences((object)doc);
            var matesAfter=MateNames((object)doc);
            if(!matesBefore.ToHashSet().SetEquals(matesAfter))throw new InvalidOperationException("Mate feature names changed after replacement; inspect manually");
            return new {previous_name=name,old_path=old,replacement_path=target,replacement_configuration=config,
                mate_features_before=matesBefore,mate_features_after=matesAfter,rebuilt,saved=false,
                note="Reattached mates require visual solver verification; replacement instance may be renamed."};
        }
        catch(Exception ex) when(attempted)
        {throw new InvalidOperationException("Replacement may have partially changed assembly. NOT saved; inspect before retry/save. "+ex.Message,ex);}
        finally{doc.ClearSelection2(true);}
    }
    private static void InterferenceOptions(dynamic mgr,bool touching)
    {
        mgr.TreatCoincidenceAsInterference=touching;
        mgr.IgnoreHiddenBodies=false;
        mgr.TreatSubAssembliesAsComponents=false;
        mgr.IncludeMultibodyPartInterferences=true;
        mgr.ShowIgnoredInterferences=true;
    }
    private object CheckInterference(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        var resolved=ResolvedComponents((object)doc);
        bool touching=a.GetProperty("include_touching").GetBoolean();
        doc.ClearSelection2(true);
        dynamic mgr=doc.InterferenceDetectionManager;
        try
        {
            InterferenceOptions((object)mgr,touching);mgr.UseTransform=false;
            var items=CheckedArray((object?)mgr.GetInterferences());
            int count=(int)mgr.GetInterferenceCount();
            if(count<0||count!=items.Length) throw new InvalidOperationException("Interference count inconsistent");
            var rows=new List<object>();
            foreach(object item in items)
            {
                dynamic i=item;
                string[] names=AsArray((object?)i.Components).Select(o=>(string)((dynamic)o).Name2).ToArray();
                double volume=(double)i.Volume;
                if(names.Length!=(int)i.GetComponentCount()||!double.IsFinite(volume)||volume<0)
                    throw new InvalidOperationException("Invalid interference result");
                rows.Add(new {components=names,volume_mm3=volume*1e9,ignored=(bool)i.Ignore,possible=(bool)i.IsPossibleInterference});
            }
            VerifyConfiguration((object)doc,a);
            return new {count,interferences=rows.Take(1000).ToArray(),truncated=count>1000,checked_non_suppressed=resolved.Length,include_touching=touching,
                scope="Static current configuration; suppressed components excluded. Not continuous collision detection."};
        }
        finally{mgr.Done();}
    }
    private object CheckCollisionPath(dynamic app,JsonElement a)
    {
        // Discrete translation checks with the documented transform API; no Transform2 writes.
        dynamic doc=ReadAssembly((object)app,a);
        var components=ResolvedComponents((object)doc);
        // The transform manager is used only on simple, fully resolved flat assemblies.
        if(components.Any(o=>DocCode(LocalComponentPath(o))!=1))
            throw new InvalidOperationException("Sampled collision check supports flat part-only assemblies; use static interference for nested assemblies");
        string name=Str(a,"name");dynamic c=ExactComponent((object)doc,name);
        int moving=Array.FindIndex(components,o=>(string)((dynamic)o).Name2==name);
        if(moving<0||components.Length<2)throw new InvalidOperationException("At least two resolved parts required");
        if(DocCode(LocalComponentPath((object)c))!=1)
            throw new InvalidOperationException("Path check supports one resolved external top-level part");
        double[] original=Transform((object)c);
        double[] end={Millimetres(a,"x_mm"),Millimetres(a,"y_mm"),Millimetres(a,"z_mm")};
        int samples=a.GetProperty("samples").GetInt32();
        if(samples is <2 or >100) throw new ArgumentException("2..100 sample positions");
        bool touching=a.GetProperty("include_touching").GetBoolean();
        dynamic math=app.GetMathUtility();
        doc.ClearSelection2(true);
        dynamic mgr=doc.InterferenceDetectionManager;
        var rows=new List<object>();int hits=0;
        try
        {
            InterferenceOptions((object)mgr,touching);
            mgr.UseTransform=true;
            for(int i=0;i<samples;i++)
            {
                double t=(double)i/(samples-1);
                double[] pose=(double[])original.Clone();
                for(int j=0;j<3;j++)pose[9+j]=original[9+j]+(end[j]-original[9+j])*t;
                object?[] transforms=new object?[components.Length];
                transforms[moving]=math.CreateTransform(pose);
                // SetComponentsAndTransforms takes absolute transforms; null means unchanged.
                int status=(int)mgr.SetComponentsAndTransforms(components,transforms);
                if(status!=1)throw new InvalidOperationException($"SetComponentsAndTransforms failed at sample {i}: {status}");
                var items=CheckedArray((object?)mgr.GetInterferences());
                if((int)mgr.GetInterferenceCount()!=items.Length)
                    throw new InvalidOperationException($"Inconsistent count at sample {i}");
                var namesSet=new HashSet<string>();
                bool selfInterference=false;
                foreach(object item in items)
                {
                    dynamic interference=item;
                    var namesInPair=AsArray((object?)interference.Components).Select(o=>(string)((dynamic)o).Name2).ToArray();
                    if(namesInPair.Length!=(int)interference.GetComponentCount())throw new InvalidOperationException("Interference components inconsistent");
                    if(namesInPair.Contains(name))
                    {
                        foreach(string other in namesInPair.Where(n=>n!=name))namesSet.Add(other);
                        if(namesInPair.All(n=>n==name))selfInterference=true;
                    }
                }
                string[] names=namesSet.OrderBy(n=>n,StringComparer.Ordinal).ToArray();
                if(names.Length>0||selfInterference)hits++;
                rows.Add(new{sample=i,position_mm=ToPosition(pose),interfering_components=names,self_interference=selfInterference});
            }
            VerifyConfiguration((object)doc,a);
            if(!MatchesTransform(Transform((object)c),original))throw new InvalidOperationException("Real component transform changed; inspect assembly");
            return new {name,samples,hit_samples=hits,results=rows,include_touching=touching,
                scope="Hypothetical sampled transforms only; ignores mate kinematics and can miss collisions between samples. Not a certified clearance result."};
        }
        finally{mgr.Done();}
    }
    private object GetComponentColor(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        string name=Str(a,"name");dynamic c=ExactComponent((object)doc,name);
        var values=AsArray((object?)c.GetMaterialPropertyValues2(1,null)).Select(Convert.ToDouble).ToArray();
        if(values.Length!=9||values.Any(v=>!double.IsFinite(v)))throw new InvalidOperationException("Component appearance unavailable");
        return new {name,material_values=values,has_override=!values.All(v=>v==-1),note="Assembly instance appearance; not physical material."};
    }
    private object SetComponentColor(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        string name=Str(a,"name");dynamic c=ExactComponent((object)doc,name);
        string hex=Str(a,"color");
        if(hex.Length!=7||hex[0]!='#')throw new ArgumentException("Expected #RRGGBB");
        double transparency=Num(a,"transparency");
        if(transparency<0||transparency>1)throw new ArgumentException("Transparency 0..1");
        double[] desired={Convert.ToByte(hex.Substring(1,2),16)/255d,Convert.ToByte(hex.Substring(3,2),16)/255d,
            Convert.ToByte(hex.Substring(5,2),16)/255d,0.3,0.8,0.3,0.2,transparency,0};
        c.SetMaterialPropertyValues2(desired,1,null);
        var actual=AsArray((object?)c.GetMaterialPropertyValues2(1,null)).Select(Convert.ToDouble).ToArray();
        if(actual.Length!=9||new[]{0,1,2,7}.Any(i=>!double.IsFinite(actual[i])||Math.Abs(actual[i]-desired[i])>0.005))
            throw new InvalidOperationException("Appearance verification failed; may be changed, inspect before save");
        VerifyConfiguration((object)doc,a);
        doc.GraphicsRedraw2();
        return new {name,color=hex,transparency,material_values=actual,saved=false,
            note="Instance override; higher-priority face/display-state appearance may mask it. No physical material assigned."};
    }
    private object BomSnapshot(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        _=ResolvedComponents((object)doc);
        string scope=Str(a,"scope");
        if(scope is not ("top_level" or "parts_only"))throw new ArgumentException("Invalid BOM scope");
        var entries=new List<(string name,string path,string configuration)>();
        // Traverse hierarchy so exclusion of a parent excludes its descendants.
        int suppressed=0,excluded=0,scanned=0;
        void Visit(object obj,int depth)
        {
            if(depth>64||++scanned>100000)throw new InvalidOperationException("Assembly hierarchy safety limit");
            dynamic c=obj;
            if((int)c.GetSuppression2()==0){suppressed++;return;}
            var flags=AsArray((object?)c.GetExcludeFromBOM2(1,null));
            if(flags.Length!=1)throw new InvalidOperationException("Cannot verify BOM exclusion state");
            if(Convert.ToBoolean(flags[0])){excluded++;return;}
            string path=LocalComponentPath((object)c);
            if(scope=="top_level"||DocCode(path)==1)
                entries.Add(((string)c.Name2,path,(string)c.ReferencedConfiguration));
            else foreach(object child in AsArray((object?)c.GetChildren()))Visit(child,depth+1);
        }
        foreach(object o in AssemblyComponents((object)doc,true))Visit(o,0);
        var rows=entries.GroupBy(x=>(x.path.ToUpperInvariant(),x.configuration)).OrderBy(g=>g.Key.Item1).ThenBy(g=>g.Key.configuration)
            .Select(g=>new{file_name=Path.GetFileName(g.First().path),path=g.First().path,configuration=g.Key.configuration,quantity=g.Count()}).ToArray();
        if(rows.Length>10000)throw new InvalidOperationException("BOM exceeds 10000 distinct rows");
        VerifyConfiguration((object)doc,a);
        return new {scope,configuration=ActiveConfig((object)doc),rows,distinct_rows=rows.Length,total_quantity=entries.Count,suppressed,excluded,
            note="Instance-count BOM grouped by source file and referenced configuration. Not native table semantics (custom part numbers, promoted children, weldment cut lists)."};
    }
    private object InsertBomTable(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        _=ResolvedComponents((object)doc);
        string template=Within(Str(a,"template"),exists:true,extensions:new[]{".sldbomtbt"});
        string config=Str(a,"configuration");
        int type=Str(a,"scope") switch {"parts_only"=>1,"top_level"=>2,"indented"=>3,_=>throw new ArgumentException("Invalid BOM scope")};
        double x=Millimetres(a,"x_mm"),y=Millimetres(a,"y_mm");
        try
        {
            doc.ClearSelection2(true);
            // IModelDocExtension.InsertBomTable3 is the documented 8-argument assembly API.
            dynamic? table=doc.Extension.InsertBomTable3(template,x,y,type,config,false,type==3?1:3,false);
            if(table is null)throw new InvalidOperationException("BOM table insertion failed");
            dynamic? feature=table.BomFeature.GetFeature();
            if(feature is null)throw new InvalidOperationException("BOM feature not returned");
            string name=(string)feature.Name;
            if(string.IsNullOrEmpty(name)||!(bool)doc.EditRebuild3())
                throw new InvalidOperationException("BOM feature/rebuild not verified");
            VerifyConfiguration((object)doc,a);
            return new {feature_name=name,scope=Str(a,"scope"),configuration=config,rebuilt=true,saved=false,
                note="Native SOLIDWORKS BOM table; verify columns, part numbers and quantities against design intent."};
        }
        catch(Exception ex){throw new InvalidOperationException("BOM table may have been inserted. NOT saved; examine before retry. "+ex.Message,ex);}
    }

}
