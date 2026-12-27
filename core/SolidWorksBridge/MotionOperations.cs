using System.Text;
using System.Text.Json;

namespace Kosuke.Cad;

internal sealed partial class CadBridge
{
    private static dynamic MotionManager(dynamic doc)
        => doc.Extension.GetMotionStudyManager() ?? throw new InvalidOperationException("Motion Study Manager unavailable; check SOLIDWORKS installation/license");
    private static string[] StudyNames(dynamic manager)
    {
        object? raw=manager.GetMotionStudyNames();
        if(raw is not null && raw is not Array)throw new InvalidOperationException("Unexpected motion study names");
        return AsArray(raw).Select(x=>Convert.ToString(x)??"").ToArray();
    }
    private static string StudyKind(int t)=>t switch {1=>"animation",2=>"basic_motion",4=>"motion_analysis",_=>"unsupported_or_non_motion"};
    private static dynamic ExactStudy(dynamic manager,string name)
    {
        if(!StudyNames((object)manager).Contains(name,StringComparer.Ordinal))
            throw new InvalidOperationException("Exact Motion Study tab name required");
        dynamic? study=manager.GetMotionStudy(name);
        if(study is null||(int)study.StudyType is not (1 or 2 or 4))
            throw new InvalidOperationException("Unsupported or unavailable Motion Study type");
        return study;
    }
    private static void RequireNotPlaying(dynamic manager)
    {
        foreach(string name in StudyNames((object)manager))
        {
            dynamic? s=manager.GetMotionStudy(name);
            if(s is not null&&(int)s.StudyType is (1 or 2 or 4)&&(bool)s.IsPlaying)
                throw new InvalidOperationException("Stop the playing study manually");
        }
    }
    private static void ActivateStudy(dynamic study)
    {
        if(!(bool)study.IsActive)study.Activate();
        if(!(bool)study.IsActive)throw new InvalidOperationException("Motion Study activation failed");
    }
    private object ListMotionStudies(dynamic app,JsonElement a)
    {
        dynamic doc=ReadAssembly((object)app,a);
        dynamic manager=MotionManager((object)doc);
        var rows=new List<object>();
        foreach(string name in StudyNames((object)manager))
        {
            dynamic? study=manager.GetMotionStudy(name);
            int type=study is null?0:(int)study.StudyType;
            if(type is not (1 or 2 or 4)) {rows.Add(new{name,type=StudyKind(type),type_code=type});continue;}
            double duration=(double)study.GetDuration();
            if(!double.IsFinite(duration)||duration<0)throw new InvalidOperationException("Invalid study duration");
            rows.Add(new{name,type=StudyKind(type),type_code=type,duration_sec=duration,active=(bool)study.IsActive,playing=(bool)study.IsPlaying});
        }
        return new {studies=rows,count=rows.Count,configuration=ActiveConfig((object)doc)};
    }
    private object CreateMotionAnimation(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        _=ResolvedComponents((object)doc);
        dynamic manager=MotionManager((object)doc);
        RequireNotPlaying((object)manager);
        string name=Str(a,"study_name"),kind=Str(a,"animation");
        if(string.IsNullOrWhiteSpace(name)||name.Length>100||name.Any(char.IsControl)||StudyNames((object)manager).Contains(name,StringComparer.OrdinalIgnoreCase))
            throw new ArgumentException("New unique study name required");
        double duration=Num(a,"duration_sec");
        if(duration<1||duration>120)throw new ArgumentException("Duration 1..120 seconds");
        int axis=Str(a,"axis") switch {"x"=>0,"y"=>1,"z"=>2,_=>throw new ArgumentException("Invalid axis")};
        int turns=a.GetProperty("rotations").GetInt32();
        int direction=Str(a,"direction") switch {"clockwise"=>0,"counterclockwise"=>1,_=>throw new ArgumentException("Invalid direction")};
        if(turns is <1 or >10||kind is not ("turntable" or "explode" or "collapse"))throw new ArgumentException("Invalid animation");
        try
        {
            dynamic? study=manager.CreateMotionStudy();
            if(study is null)throw new InvalidOperationException("CreateMotionStudy failed");
            study.Name=name; study.StudyType=1;
            if((string)study.Name!=name||(int)study.StudyType!=1)throw new InvalidOperationException("Study identity not verified");
            ActivateStudy((object)study);
            bool ok=kind switch {
                "turntable"=>(bool)study.CreateByRotateModel(false,axis,turns,direction,duration,0d),
                "explode"=>(bool)study.CreateByExplode(false,duration,0d),
                _=>(bool)study.CreateByCollapse(false,duration,0d)
            };
            double actual=(double)study.GetDuration();
            if(!ok||!double.IsFinite(actual)||actual+0.01<duration||!StudyNames((object)manager).Contains(name))
                throw new InvalidOperationException("Animation creation/duration not verified. Explode/collapse require existing configured exploded view.");
            VerifyConfiguration((object)doc,a);
            return new {study_name=name,animation=kind,duration_sec=actual,type="animation",saved=false,
                note="Actual SOLIDWORKS Motion Study tab; turntable rotates the view, not a physical part or motor. Check timeline before export."};
        }
        catch(Exception ex){throw new InvalidOperationException("A new/partial Motion Study may remain. NOT saved; inspect tab before retry. "+ex.Message,ex);}
    }
    private object CalculateMotionStudy(dynamic app,JsonElement a)
    {
        dynamic doc=WritableAssembly((object)app,a);
        _=ResolvedComponents((object)doc);
        dynamic manager=MotionManager((object)doc);
        RequireNotPlaying((object)manager);
        string name=Str(a,"study_name");
        dynamic study=ExactStudy((object)manager,name);
        ActivateStudy((object)study);
        if(!(bool)study.Calculate())throw new InvalidOperationException("Motion calculation failed; inspect motion tab/license/settings");
        VerifyConfiguration((object)doc,a);
        return new {study_name=name,type=StudyKind((int)study.StudyType),calculated=true,saved=false,
            note="API calculation completed; physical accuracy, convergence and results not independently validated."};
    }
    private object ExportMotionVideo(dynamic app,JsonElement a)
    {
        // Motion export can activate a study and alter its timebar; therefore editable copy only.
        dynamic doc=WritableAssembly((object)app,a);
        _=ResolvedComponents((object)doc);
        string output=Within(Str(a,"target"),fresh:true,extensions:new[]{".avi"});
        if(!Directory.Exists(Path.GetDirectoryName(output)))throw new DirectoryNotFoundException("Create the output folder first");
        dynamic manager=MotionManager((object)doc);
        RequireNotPlaying((object)manager);
        string name=Str(a,"study_name");
        dynamic study=ExactStudy((object)manager,name);
        double fps=Num(a,"fps");
        if(fps<1||fps>60)throw new ArgumentException("FPS must be 1..60");
        double duration=(double)study.GetDuration();
        if(!double.IsFinite(duration)||duration<=0||duration*fps>18000)throw new ArgumentException("Invalid or too long study; maximum 18000 frames per export");
        ActivateStudy((object)study);
        dynamic parameter=manager.CreateAVIParameter();
        parameter.FramePerSecond=fps;
        parameter.SaveEntireAnimation=true;
        parameter.OutputType=1; // swAnimationOutput_AVI
        parameter.RendererType=0; // SOLIDWORKS screen
        if(!(bool)study.SaveToAVI(output,parameter))
            throw new IOException("SaveToAVI failed; inspect partial file and codec dialogs; do not retry blindly");
        VerifyConfiguration((object)doc,a);
        if(!File.Exists(output)||new FileInfo(output).Length<=12)throw new IOException("AVI file not found or empty");
        using(var stream=File.OpenRead(output))
        {
            byte[] head=new byte[12];stream.ReadExactly(head);
            if(Encoding.ASCII.GetString(head,0,4)!="RIFF"||Encoding.ASCII.GetString(head,8,4)!="AVI ")
                throw new IOException("Export file is not RIFF AVI; inspect output");
        }
        return new {study_name=name,path=output,bytes=new FileInfo(output).Length,fps,duration_sec=duration,
            exported=true,model_saved=false,note="AVI header and nonempty file verified, playback/content must be reviewed. Study/timeline may remain active; no automatic solver calculation."};
    }
}
