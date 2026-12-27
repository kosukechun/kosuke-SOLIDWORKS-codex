"""Windows COM backend. No COM pointer is retained across requests/threads."""
from contextlib import contextmanager
from pathlib import Path
import sys
from .config import Settings, BridgeError
from .geometry import Profile

DOC_TYPES = {1:"part",2:"assembly",3:"drawing"}
SUFFIX_TYPES = {".sldprt":1,".sldasm":2,".slddrw":3}

class SolidWorksBackend:
    def __init__(self, settings: Settings):
        self.settings = settings

    @contextmanager
    def session(self):
        if sys.platform != "win32":
            raise BridgeError("SOLIDWORKS COM requires native Windows; use mock on this OS")
        import pythoncom
        from win32com.client import dynamic
        pythoncom.CoInitialize()
        app = None
        try:
            try:
                app = dynamic.Dispatch(pythoncom.GetActiveObject("SldWorks.Application").QueryInterface(pythoncom.IID_IDispatch))
            except Exception as exc:
                raise BridgeError("Start SOLIDWORKS in the same Windows login/session and retry") from exc
            yield app
        finally:
            app = None
            pythoncom.CoUninitialize()

    @staticmethod
    def call(obj, name, *args):
        # Flag documented COM methods explicitly (including argument-less methods).
        # This avoids late-bound IDispatch treating a method as a property.
        flag = getattr(obj, "_FlagAsMethod", None)
        if flag:
            flag(name)
        return getattr(obj,name)(*args)

    @staticmethod
    def int_ref():
        import pythoncom
        from win32com.client import VARIANT
        return VARIANT(pythoncom.VT_BYREF | pythoncom.VT_I4, 0)

    @staticmethod
    def empty():
        import pythoncom
        from win32com.client import VARIANT
        return VARIANT(pythoncom.VT_DISPATCH, None)

    def status(self):
        with self.session() as app:
            return {"connected":True,"backend":"solidworks","revision":str(self.call(app,"RevisionNumber"))}

    def _identity(self,doc):
        return {"title":str(self.call(doc,"GetTitle")), "path":str(self.call(doc,"GetPathName")),
                "type":DOC_TYPES.get(int(self.call(doc,"GetType")),"unknown")}

    def _doc(self,app,path=None,part=False):
        doc=app.ActiveDoc
        if doc is None:
            raise BridgeError("No active document")
        ident=self._identity(doc)
        if not ident["path"]:
            raise BridgeError("Save a practice copy to the workspace first")
        actual=self.settings.path(ident["path"],exists=True)
        if path is not None and actual != path:
            raise BridgeError("Active document differs from expected path; activate it in SOLIDWORKS")
        if part and ident["type"]!="part":
            raise BridgeError("Operation requires a part document")
        return doc

    def active(self):
        with self.session() as app:
            return self._identity(self._doc(app))

    def open_model(self,path,read_only):
        with self.session() as app:
            errors,warnings=self.int_ref(),self.int_ref()
            # Silent=1, ReadOnly=2. Read-only cannot upgrade an existing open document.
            doc=self.call(app,"OpenDoc6",str(path),SUFFIX_TYPES[path.suffix.lower()],
                          1|(2 if read_only else 0),"",errors,warnings)
            if doc is None or errors.value:
                raise BridgeError(f"OpenDoc6 failed: errors={errors.value}, warnings={warnings.value}")
            return {**self._identity(doc),"warnings":warnings.value,
                    "requested_read_only":read_only,"note":"Activate document manually if not active"}

    def _writable_part(self,app,path):
        doc=self._doc(app,path,True)
        if self.call(doc,"IsOpenedReadOnly"):
            raise BridgeError("Part is opened read-only; reopen approved working copy editable")
        return doc

    def _feature_iter(self,doc,limit=2000):
        f=self.call(doc,"FirstFeature")
        count=0
        while f is not None and count<limit:
            yield f
            f=self.call(f,"GetNextFeature")
            count+=1

    def features(self,path,limit):
        with self.session() as app:
            doc=self._doc(app,path)
            rows=[{"name":str(f.Name),"type":str(self.call(f,"GetTypeName2"))}
                  for f in self._feature_iter(doc,limit+1)]
            return {"features":rows[:limit],"truncated":len(rows)>limit,"scope":"top-level features"}

    def dimensions(self,path,limit):
        with self.session() as app:
            doc=self._doc(app,path)
            rows=[]; seen=set(); skipped=0
            for f in self._feature_iter(doc):
                try:
                    dd=self.call(f,"GetFirstDisplayDimension")
                    for _ in range(1000):
                        if dd is None:
                            break
                        d=self.call(dd,"GetDimension2",0)
                        if d is not None:
                            name=str(d.FullName)
                            if name not in seen:
                                seen.add(name)
                                rows.append({"name":name,"value_si":float(d.SystemValue),"read_only":bool(d.ReadOnly)})
                        if len(rows)>limit:
                            return {"dimensions":rows[:limit],"truncated":True,"skipped_features":skipped}
                        dd=self.call(f,"GetNextDisplayDimension",dd)
                except Exception:
                    skipped+=1
            return {"dimensions":rows,"truncated":False,"skipped_features":skipped,
                    "scope":"discoverable display dimensions; may be incomplete"}

    def configuration_names(self,path):
        with self.session() as app:
            doc=self._doc(app,path)
            return {"names":list(self.call(doc,"GetConfigurationNames") or []),
                    "active":str(doc.ConfigurationManager.ActiveConfiguration.Name)}

    def switch_configuration(self,path,name):
        with self.session() as app:
            doc=self._writable_part(app,path)
            if name not in (self.call(doc,"GetConfigurationNames") or ()):
                raise BridgeError("Unknown configuration")
            old=str(doc.ConfigurationManager.ActiveConfiguration.Name)
            try:
                if not self.call(doc,"ShowConfiguration2",name) or not self.call(doc,"EditRebuild3"):
                    raise BridgeError("Activation/rebuild failed")
                if str(doc.ConfigurationManager.ActiveConfiguration.Name)!=name:
                    raise BridgeError("Active configuration mismatch")
            except Exception as exc:
                try:
                    restored=bool(self.call(doc,"ShowConfiguration2",old) and self.call(doc,"EditRebuild3"))
                except Exception:
                    restored=False
                raise BridgeError(f"Configuration switch failed, rollback={restored}; inspect model") from exc
            return {"previous":old,"active":name,"rebuilt":True,"saved":False}

    def components(self,path,limit,offset=0,top_level_only=False):
        with self.session() as app:
            doc=self._doc(app,path)
            if self._identity(doc)["type"]!="assembly":
                raise BridgeError("Assembly required")
            components=self.call(doc,"GetComponents",top_level_only) or ()
            return {"components":[{"name":str(c.Name2),"configuration":str(c.ReferencedConfiguration)}
                                  for c in components[offset:offset+limit]],"truncated":len(components)>offset+limit,"count":len(components),"offset":offset}

    def mass(self,path):
        with self.session() as app:
            return self._mass(self._doc(app,path))

    def _mass(self,doc):
        if self._identity(doc)["type"] not in ("part","assembly"):
            raise BridgeError("Mass properties require part or assembly")
        mass=self.call(doc.Extension,"CreateMassProperty")
        if mass is None:
            raise BridgeError("Mass properties unavailable")
        mass.UseSystemUnits=True
        return {"mass_kg":float(mass.Mass),"volume_m3":float(mass.Volume),
                "surface_area_m2":float(mass.SurfaceArea),
                "center_of_mass_m":list(mass.CenterOfMass),
                "note":"SOLIDWORKS values; verify material, overrides, suppression and configuration"}

    def _save_as(self,doc,path):
        if path.exists():
            raise BridgeError("Refusing to overwrite output")
        path.parent.mkdir(parents=True,exist_ok=True)
        errors,warnings=self.int_ref(),self.int_ref()
        self.call(doc,"ClearSelection2",True)
        ok=self.call(doc.Extension,"SaveAs",str(path),0,1,self.empty(),errors,warnings)
        if not ok or errors.value or not path.is_file() or not path.stat().st_size:
            raise BridgeError(f"SaveAs failed: errors={errors.value}, warnings={warnings.value}; inspect any partial file")
        return {"path":str(path),"saved":True,"warnings":warnings.value}

    def create_profile(self,path,profile:Profile):
        template=self.settings.part_template
        if not template or template.suffix.lower()!=".prtdot" or not template.is_file():
            raise BridgeError("Configure SWBRIDGE_PART_TEMPLATE to a blank existing .prtdot file")
        with self.session() as app:
            doc=self.call(app,"NewDocument",str(template),0,0.0,0.0)
            if doc is None or self._identity(doc)["type"]!="part":
                raise BridgeError("New part could not be created")
            # First reference plane: independent of UI localization (normally Front).
            try:
                fm=doc.FeatureManager
                first=next((f for f in self._feature_iter(doc) if self.call(f,"GetTypeName2")=="RefPlane"),None)
                if first is None:
                    raise BridgeError("No reference plane in template")
                existing={str(f.Name) for f in self._feature_iter(doc)}
                self.call(doc,"ClearSelection2",True)
                if not self.call(first,"Select2",False,0):
                    raise BridgeError("Unable to select reference plane")
                sm=doc.SketchManager
                self.call(sm,"InsertSketch",True)
                if sm.ActiveSketch is None:
                    raise BridgeError("Unable to enter sketch")
                mm=lambda n:n/1000.0
                if profile.shape=="rectangle":
                    entities=self.call(sm,"CreateCenterRectangle",0.,0.,0.,mm(profile.width_mm)/2,mm(profile.height_mm)/2,0.)
                    if not entities:
                        raise BridgeError("Rectangle failed")
                else:
                    if self.call(sm,"CreateCircleByRadius",0.,0.,0.,mm(profile.diameter_mm)/2) is None:
                        raise BridgeError("Circle failed")
                for h in profile.holes:
                    if self.call(sm,"CreateCircleByRadius",mm(h.x_mm),mm(h.y_mm),0.,mm(h.diameter_mm)/2) is None:
                        raise BridgeError("Hole loop failed")
                self.call(sm,"InsertSketch",True)
                candidates=[f for f in self._feature_iter(doc) if str(f.Name) not in existing
                            and self.call(f,"GetTypeName2")=="ProfileFeature"]
                if len(candidates)!=1:
                    raise BridgeError("Could not uniquely identify new sketch")
                sketch_feature=candidates[0]
                self.call(doc,"ClearSelection2",True)
                if not self.call(sketch_feature,"Select2",False,0):
                    raise BridgeError("Sketch selection failed")
                # Legacy API retained for broad SOLIDWORKS version coverage.
                feature=self.call(fm,"FeatureExtrusion2",True,False,False,0,0,
                    mm(profile.depth_mm),0.,False,False,False,False,0.,0.,
                    False,False,False,False,True,False,True,0,0.,False)
                if feature is None or not self.call(doc,"EditRebuild3"):
                    raise BridgeError("Extrusion/rebuild failed")
                self.call(doc,"ClearSelection2",True)
                measured=self._mass(doc)["volume_m3"]
                expected=profile.volume_mm3()*1e-9
                if abs(measured-expected)>max(expected*1e-5,1e-15):
                    raise BridgeError("CAD volume differs from expected profile, inspect unsaved part")
                result=self._save_as(doc,path)
                return {**result,"feature":str(feature.Name),"volume_m3":measured}
            except Exception as exc:
                raise BridgeError(f"Creation failed; inspect the unsaved new part (nothing auto-closed): {exc}") from exc

    def _dim(self,doc,name):
        d=self.call(doc,"Parameter",name)
        if d is None:
            raise BridgeError("Dimension not found; use e.g. D1@Sketch1 (exact name)")
        return d

    def get_dimension(self,path,name):
        with self.session() as app:
            d=self._dim(self._doc(app,path,True),name)
            return {"name":name,"value_si":float(d.SystemValue),"read_only":bool(d.ReadOnly)}

    def set_dimension(self,path,name,value_si):
        with self.session() as app:
            doc=self._writable_part(app,path)
            d=self._dim(doc,name)
            if d.ReadOnly:
                raise BridgeError("Dimension is read-only/driven")
            old=float(d.SystemValue)
            try:
                code=self.call(d,"SetSystemValue3",value_si,1,None)
                if code!=0 or not self.call(doc,"EditRebuild3"):
                    raise BridgeError(f"Dimension/rebuild failed: status={code}")
                actual=float(d.SystemValue)
                if abs(actual-value_si)>max(abs(value_si)*1e-8,1e-12):
                    raise BridgeError("Dimension differs from requested value")
            except Exception as exc:
                try:
                    restored=self.call(d,"SetSystemValue3",old,1,None)==0 and self.call(doc,"EditRebuild3")
                    restored=bool(restored and abs(float(d.SystemValue)-old)<=max(abs(old)*1e-8,1e-12))
                except Exception:
                    restored=False
                raise BridgeError(f"Change failed; rollback verified={restored}; inspect part before saving: {exc}") from exc
            return {"name":name,"previous_si":old,"value_si":actual,"rebuilt":True,"saved":False}

    def rebuild(self,path):
        with self.session() as app:
            if not self.call(self._writable_part(app,path),"EditRebuild3"):
                raise BridgeError("Rebuild failed")
            return {"rebuilt":True}

    def save(self,path):
        with self.session() as app:
            doc=self._writable_part(app,path)
            errors,warnings=self.int_ref(),self.int_ref()
            if not self.call(doc,"Save3",1,errors,warnings) or errors.value:
                raise BridgeError(f"Save3 failed: errors={errors.value}, warnings={warnings.value}")
            return {"saved":True,"path":str(path),"warnings":warnings.value}

    def export(self,path,target):
        with self.session() as app:
            doc=self._doc(app,path)
            kind=self._identity(doc)["type"]
            if (target.suffix.lower()==".pdf") != (kind=="drawing"):
                raise BridgeError("PDF requires a drawing; STEP/STL requires a part or assembly")
            return self._save_as(doc,target)

    def _hybrid_only(self,*args,**kwargs):
        raise BridgeError("This operation requires the hybrid C# CAD engine")
    dependencies=copy_document=create_assembly=add_components=move_component=set_component_suppressed=save_assembly=advanced=_hybrid_only
