using System.Reflection;
using System.Text.Json;
using System.Xml;
using System.Xml.Linq;

namespace Kosuke.Cad;

internal sealed partial class CadBridge
{
    // Resolve feature IDs from the installed SOLIDWORKS SDK constants, not a stale guessed enum.
    private Assembly? swConstants;
    private int InstalledEnum(dynamic app,string type,string member)
    {
        if(swConstants is null)
        {
            string directory=(string)app.GetExecutablePath();
            if(File.Exists(directory))directory=Path.GetDirectoryName(directory)!;
            var candidates=new[]{Path.Combine(directory,"api","redist","SolidWorks.Interop.swconst.dll"),
                Path.Combine(directory,"SolidWorks.Interop.swconst.dll")};
            string? library=candidates.FirstOrDefault(File.Exists);
            if(library is null)throw new InvalidOperationException("Installed SOLIDWORKS API constants DLL not found. Install/repair SOLIDWORKS API components, not an old SDK copy.");
            swConstants=Assembly.LoadFrom(library);
        }
        var enumType=swConstants.GetType("SolidWorks.Interop.swconst."+type,true)!;
        return Convert.ToInt32(Enum.Parse(enumType,member));
    }
    private string? DefaultTemplate(dynamic app,bool assembly)
    {
        string? configured=assembly?assemblyTemplate:partTemplate;
        if(!string.IsNullOrWhiteSpace(configured))return configured;
        try
        {
            int id=InstalledEnum((object)app,"swUserPreferenceStringValue_e",assembly?"swDefaultTemplateAssembly":"swDefaultTemplatePart");
            return (string)app.GetUserPreferenceStringValue(id);
        }
        catch {return null;}
    }
    private dynamic CheckedPart(dynamic app,JsonElement a,bool write=false)
    {
        string path=Within(Str(a,"path"),exists:true,extensions:new[]{".sldprt"});
        dynamic doc=Active((object)app,path,part:true,write:write);
        VerifyConfiguration((object)doc,a);
        RequireLocal(DiskDependencies((object)app,path));
        RequireLocal(ParseDependencies((object?)doc.GetDependencies2(true,false,false)));
        if(write && doc.SketchManager.ActiveSketch is not null)
            throw new InvalidOperationException("Finish editing the active sketch before modifying the part");
        return doc;
    }
    private static string MaterialName(dynamic doc,string config,out string database)
        => (string)doc.GetMaterialPropertyName2(config,out database);
    private object GetPartMaterial(dynamic app,JsonElement a)
    {
        dynamic doc=CheckedPart((object)app,a);
        string config=Str(a,"configuration");
        string material=MaterialName((object)doc,config,out string database);
        return new {configuration=config,material,database,assigned=!string.IsNullOrWhiteSpace(material),
            note="Part configuration material; per-body overrides and Simulation study overrides not inferred"};
    }
    private object SetPartMaterial(dynamic app,JsonElement a)
    {
        dynamic doc=CheckedPart((object)app,a,true);
        string config=Str(a,"configuration"),material=Str(a,"material");
        string database=Within(Str(a,"database"),exists:true,extensions:new[]{".sldmat"});
        // Only read the explicitly approved local material database; no external XML fetch.
        if(new FileInfo(database).Length>20_000_000)throw new ArgumentException("Material database exceeds size limit");
        using(var reader=XmlReader.Create(database,new XmlReaderSettings{DtdProcessing=DtdProcessing.Prohibit,XmlResolver=null,MaxCharactersInDocument=20_000_000}))
        {
            var xml=XDocument.Load(reader);
            int matches=xml.Descendants().Count(x=>x.Name.LocalName=="material"&&(string?)x.Attribute("name")==material);
            if(matches!=1)throw new ArgumentException("Material name must occur exactly once in approved .sldmat");
        }
        string old=MaterialName((object)doc,config,out string oldDb);
        try
        {
            doc.SetMaterialPropertyName2(config,database,material);
            string actual=MaterialName((object)doc,config,out string actualDb);
            // The API may return either the database basename or the full path.
            if(actual!=material||!string.Equals(Path.GetFileNameWithoutExtension(actualDb),Path.GetFileNameWithoutExtension(database),StringComparison.OrdinalIgnoreCase)
                ||!(bool)doc.EditRebuild3())
                throw new InvalidOperationException("Material readback/rebuild mismatch");
            VerifyConfiguration((object)doc,a);
            return new {configuration=config,material=actual,database=actualDb,previous_material=old,previous_database=oldDb,
                mass_properties=Mass((object)doc),saved=false,
                note="Check material properties and body-level/Simulation overrides; no solver run"};
        }
        catch(Exception ex){throw new InvalidOperationException("Material may have changed; NOT saved. Inspect before retry.",ex);}
    }
    private static double[]? VertexPoint(dynamic? vertex)
    {
        if(vertex is null)return null;
        var point=CheckedArray((object?)vertex.GetPoint()).Select(Convert.ToDouble).ToArray();
        return point.Length==3?point.Select(v=>v*1000).ToArray():null;
    }
    private static string EdgeId(dynamic doc,dynamic edge)
    {
        var bytes=CheckedArray((object?)doc.Extension.GetPersistReference3(edge)).Select(Convert.ToByte).ToArray();
        if(bytes.Length is <1 or >8192)throw new InvalidOperationException("Edge persistent ID unavailable");
        return Convert.ToBase64String(bytes);
    }
    private object ListPartEdges(dynamic app,JsonElement a)
    {
        dynamic doc=CheckedPart((object)app,a);
        bool selectedOnly=a.GetProperty("selected_only").GetBoolean();
        int limit=a.GetProperty("limit").GetInt32();
        if(limit is <1 or >1000)throw new ArgumentException("limit 1..1000");
        var edges=new List<object>();
        if(selectedOnly)
        {
            dynamic mgr=doc.SelectionManager;
            int n=(int)mgr.GetSelectedObjectCount2(-1);
            for(int i=1;i<=n;i++)
                if((int)mgr.GetSelectedObjectType3(i,-1)==1)edges.Add((object)mgr.GetSelectedObject6(i,-1));
        }
        else
        {
            foreach(object body in CheckedArray((object?)doc.GetBodies2(0,false)))
                edges.AddRange(CheckedArray((object?)((dynamic)body).GetEdges()));
        }
        return new {count=edges.Count,truncated=edges.Count>limit,selected_only=selectedOnly,
            edges=edges.Take(limit).Select(o=>{
                dynamic e=o; dynamic curve=e.GetCurve();
                return new {id=EdgeId((object)doc,o),kind=(bool)curve.IsLine()?"line":(bool)curve.IsCircle()?"circle":"other",
                    start_mm=VertexPoint((object?)e.GetStartVertex()),end_mm=VertexPoint((object?)e.GetEndVertex())};
            }).ToArray(),note="Use exact IDs from this part/configuration. Select edges visually for ambiguous geometry; topology changes invalidate IDs."};
    }
    private static void SelectEdges(dynamic doc,JsonElement a)
    {
        var ids=a.GetProperty("edge_ids").EnumerateArray().Select(e=>e.GetString()??"").ToArray();
        if(ids.Length is <1 or >100||ids.Distinct().Count()!=ids.Length)throw new ArgumentException("1..100 distinct edges required");
        doc.ClearSelection2(true);
        foreach(string id in ids)
        {
            byte[] bytes=Convert.FromBase64String(id);
            if(bytes.Length is <1 or >8192)throw new ArgumentException("Invalid edge ID");
            int state=0;
            dynamic? e=doc.Extension.GetObjectByPersistReference3(bytes,out state);
            if(state!=0||e is null)throw new InvalidOperationException("Stale edge ID; select/list edges again");
            dynamic data=doc.SelectionManager.CreateSelectData();data.Mark=1;
            if(!(bool)e.Select4(true,data))throw new InvalidOperationException("Could not select edge");
        }
        dynamic mgr=doc.SelectionManager;
        if((int)mgr.GetSelectedObjectCount2(1)!=ids.Length)throw new InvalidOperationException("Edge selection count mismatch");
        for(int i=1;i<=ids.Length;i++)
            if((int)mgr.GetSelectedObjectType3(i,1)!=1)throw new InvalidOperationException("Selection is not an edge");
    }
    private static object ConfirmFeature(dynamic doc,dynamic? feature,JsonElement a,string kind)
    {
        if(feature is null)throw new InvalidOperationException("SOLIDWORKS did not return a feature");
        string name=(string)feature.Name,type=(string)feature.GetTypeName2();
        if(string.IsNullOrEmpty(name)||string.IsNullOrEmpty(type)||!(bool)doc.EditRebuild3())
            throw new InvalidOperationException("Feature rebuild failed");
        VerifyConfiguration((object)doc,a);
        bool warning=false; int error=(int)feature.GetErrorCode2(out warning);
        if(error!=0)throw new InvalidOperationException($"Feature error={error}, warning={warning}");
        if(CheckedArray((object?)doc.GetBodies2(0,false)).Length==0)throw new InvalidOperationException("No solid body after operation");
        return new {feature_name=name,feature_type=type,operation=kind,rebuilt=true,error_code=error,is_warning=warning,saved=false,mass_properties=Mass((object)doc)};
    }
    private object AddEdgeFeature(dynamic app,JsonElement a,bool chamfer)
    {
        dynamic doc=CheckedPart((object)app,a,true);
        double size=Num(a,"size_mm")/1000;
        if(size<=0||size>1000)throw new ArgumentException("Invalid radius/distance");
        bool attempted=false;
        try
        {
            // Resolve the enum before selecting or writing.
            int featureId=chamfer?0:InstalledEnum((object)app,"swFeatureNameID_e","swFmFillet");
            SelectEdges((object)doc,a);dynamic fm=doc.FeatureManager;dynamic? feature;
            if(chamfer)
            {
                attempted=true;
                // Distance-distance, equal offsets, no tangent propagation.
                feature=fm.InsertFeatureChamfer(0,2|16,size,0d,size,0d,0d,0d);
            }
            else
            {
                dynamic data=fm.CreateDefinition(featureId);
                if(data is null||!(bool)data.Initialize(0))throw new InvalidOperationException("Cannot initialize constant-radius fillet");
                data.ConicTypeForCrossSectionProfile=0;
                data.DefaultRadius=size;data.OverflowType=0;data.PropagateToTangentFaces=false;
                attempted=true;feature=fm.CreateFeature(data);
            }
            return ConfirmFeature((object)doc,(object?)feature,a,chamfer?"chamfer":"fillet");
        }
        catch(Exception ex) when(attempted){throw new InvalidOperationException("Feature may remain in tree. NOT saved; inspect before retry. "+ex.Message,ex);}
        finally{doc.ClearSelection2(true);}
    }
    private static void SelectSketch(dynamic doc,string name,int mark)
    {
        dynamic? f=doc.FeatureByName(name);
        if(f is null||(string)f.GetTypeName2() is not ("ProfileFeature" or "3DProfileFeature"))
            throw new InvalidOperationException("Exact existing sketch feature required: "+name);
        if(!(bool)f.Select2(true,mark))throw new InvalidOperationException("Sketch selection failed");
    }
    private object AddProfileFeature(dynamic app,JsonElement a,bool sweep)
    {
        dynamic doc=CheckedPart((object)app,a,true);
        var names=a.GetProperty("profiles").EnumerateArray().Select(x=>x.GetString()??"").ToArray();
        string? path=sweep?Str(a,"sweep_path"):null;
        if(names.Length<(sweep?1:2)||names.Length>(sweep?1:20)||names.Distinct().Count()!=names.Length||names.Contains(path))
            throw new ArgumentException("Distinct sketches required");
        bool merge=a.GetProperty("merge").GetBoolean(),attempted=false;
        try
        {
            int type=sweep?InstalledEnum((object)app,"swFeatureNameID_e","swFmSweep"):0;
            doc.ClearSelection2(true);
            foreach(string name in names)SelectSketch((object)doc,name,1);
            if(sweep)SelectSketch((object)doc,path!,4);
            if((int)doc.SelectionManager.GetSelectedObjectCount2(1)!=names.Length||
               (sweep&&(int)doc.SelectionManager.GetSelectedObjectCount2(4)!=1))
                throw new InvalidOperationException("Sketch selection count differs");
            dynamic fm=doc.FeatureManager;dynamic? feature;
            if(sweep)
            {
                dynamic data=fm.CreateDefinition(type);
                if(data is null)throw new InvalidOperationException("Sweep definition unavailable");
                data.CircularProfile=false;data.ThinFeature=false;data.Merge=merge;data.FeatureScope=true;data.AutoSelect=true;
                data.TangentPropagation=false;data.TwistControlType=0;data.Direction=0;
                attempted=true;feature=fm.CreateFeature(data);
            }
            else
            {
                attempted=true;
                feature=fm.InsertProtrusionBlend2(false,false,false,1d,(short)0,(short)0,1d,1d,true,true,false,0d,0d,(short)0,merge,true,true,0);
            }
            return ConfirmFeature((object)doc,(object?)feature,a,sweep?"sweep":"loft");
        }
        catch(Exception ex) when(attempted){throw new InvalidOperationException("Possible partial feature. NOT saved; inspect tree. "+ex.Message,ex);}
        finally{doc.ClearSelection2(true);}
    }
    private object ShapeMetrics(dynamic app,JsonElement a)
    {
        dynamic doc=CheckedPart((object)app,a);
        object[] bodies=CheckedArray((object?)doc.GetBodies2(0,false));
        if(bodies.Length==0)throw new InvalidOperationException("No solid body");
        int faces=0,edges=0;
        foreach(object o in bodies){dynamic b=o;faces+=(int)b.GetFaceCount();edges+=(int)b.GetEdgeCount();}
        double[] box=CheckedArray((object?)doc.GetPartBox(true)).Select(Convert.ToDouble).ToArray();
        if(box.Length!=6||box.Any(x=>!double.IsFinite(x)))throw new InvalidOperationException("Bounding box unavailable");
        var data=Mass((object)doc);
        data["features"]=Features((object)doc,2001).Select(o=>new {name=(string)((dynamic)o).Name,type=(string)((dynamic)o).GetTypeName2()}).ToArray();
        data["body_count"]=bodies.Length;data["face_count"]=faces;data["edge_count"]=edges;
        data["bounding_box_mm"]=box.Select(x=>x*1000).ToArray();
        data["configuration"]=ActiveConfig((object)doc);data["path"]=(string)doc.GetPathName();
        data["note"]="Approximate SOLIDWORKS bounding box and topology/mass metrics. Not exact geometric equivalence.";
        return data;
    }
    private object MotionPlot(dynamic app,JsonElement a,bool export)
    {
        dynamic doc=ReadAssembly((object)app,a);
        dynamic manager=MotionManager((object)doc);
        RequireNotPlaying((object)manager);
        dynamic study=ExactStudy((object)manager,Str(a,"study_name"));
        if((int)study.StudyType!=4)throw new InvalidOperationException("Existing calculated Motion Analysis study and license required");
        dynamic? results=study.GetResults(4);
        if(results is null)throw new InvalidOperationException("Motion results unavailable; calculate in SOLIDWORKS first");
        var plots=CheckedArray((object?)results.GetPlotFeatures());
        if((int)results.GetPlotCount()!=plots.Length)throw new InvalidOperationException("Plot count mismatch");
        if(!export)return new {plots=plots.Select(o=>new{name=(string)((dynamic)o).Name}).ToArray(),count=plots.Length,
            note="Existing plots only; units/axes as configured in the study."};
        RequireWrite();
        string name=Str(a,"plot_name"),target=Within(Str(a,"target"),fresh:true,extensions:new[]{".csv"});
        var matches=plots.Where(o=>(string)((dynamic)o).Name==name).ToArray();
        if(matches.Length!=1)throw new InvalidOperationException("Exact unique plot name required");
        if(!Directory.Exists(Path.GetDirectoryName(target)))throw new DirectoryNotFoundException("Create output folder first");
        if(!(bool)results.ExportCSVFile(matches[0],target)||!File.Exists(target)||new FileInfo(target).Length==0)
            throw new IOException("Motion plot export failed; inspect output");
        return new {path=target,plot_name=name,bytes=new FileInfo(target).Length,saved_model=false,
            note="Native Motion Analysis plot CSV; confirm units, axes, calculation validity."};
    }
}
