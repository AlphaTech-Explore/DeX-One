Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
appDir = fso.GetParentFolderName(WScript.ScriptFullName)

' Kill existing dex_server.py processes
WshShell.Run "powershell -NoProfile -WindowStyle Hidden -Command ""Get-CimInstance Win32_Process -Filter 'Name=''python.exe''' | Where-Object { $_.CommandLine -like '*dex_server.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }""", 0, True
WshShell.Run "taskkill /F /IM scrcpy.exe", 0, True

' Resolve Python executable
pyExe = ""
cachePath = "D:\eyeshine-cache\python\cpython-3.12.16-windows-x86_64-none\python.exe"
If fso.FileExists(cachePath) Then
    pyExe = cachePath
ElseIf fso.FileExists(fso.BuildPath(fso.GetSpecialFolder(2).Path, "..\..\Local\Microsoft\WindowsApps\python.exe")) Then
    pyExe = fso.BuildPath(fso.GetSpecialFolder(2).Path, "..\..\Local\Microsoft\WindowsApps\python.exe")
Else
    On Error Resume Next
    Set exec = WshShell.Exec("cmd /c where python")
    If Err.Number = 0 Then
        out = exec.StdOut.ReadAll()
        lines = Split(out, vbCrLf)
        If UBound(lines) >= 0 Then
            cand = Trim(lines(0))
            If cand <> "" And fso.FileExists(cand) Then pyExe = cand
        End If
    End If
    On Error GoTo 0
End If

If pyExe = "" Then
    MsgBox "Python 3.10+ was not found." & vbCrLf & _
           "Please install Python from https://www.python.org/downloads/ " & _
           "and ensure it is on your PATH, then try again.", 16, "DeX One"
    WScript.Quit 1
End If

' Start server hidden
WshShell.Run """" & pyExe & """ """ & appDir & "\dex_server.py"" 8765", 0, False

' Poll for readiness (up to 15s)
Set http = CreateObject("MSXML2.XMLHTTP")
ready = False
For i = 1 To 30
    WScript.Sleep 500
    On Error Resume Next
    http.Open "GET", "http://127.0.0.1:8765/", False
    http.Send
    If Err.Number = 0 Then
        If http.Status = 200 Then ready = True: Exit For
    End If
    Err.Clear
    On Error GoTo 0
Next

' Open Edge kiosk
WshShell.Run "msedge --kiosk http://127.0.0.1:8765 --edge-kiosk-type=fullscreen --user-data-dir=""" & appDir & "\.edge_profile"" --no-first-run --disable-features=msVisualSearch,VisualSearch,msVisualSearchHover,msEdgeSidebarV2,EdgeSidebar,msUndersideButton,EdgeShopping,msEdgeShopping,QuickSearchShowMiniMenu,msQuickSearchMiniMenu,Translate --disable-sidebar", 1, False