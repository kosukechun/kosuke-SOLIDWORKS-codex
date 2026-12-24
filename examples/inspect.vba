' Copy into the SOLIDWORKS VBA macro editor; source text, not an SWP binary.
' Read-only check, no save.
Sub main()
    Dim swApp As SldWorks.SldWorks
    Dim swModel As SldWorks.ModelDoc2
    Set swApp = Application.SldWorks
    Set swModel = swApp.ActiveDoc
    If swModel Is Nothing Then
        MsgBox "No active document"
    Else
        MsgBox "Version: " & swApp.RevisionNumber & vbCrLf & "Title: " & swModel.GetTitle
    End If
End Sub
