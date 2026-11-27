' FloatTrans silent launcher (ASCII only to avoid codepage issues)
Option Explicit
Dim sh, fso, dir, pyw
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir

' 1) env FLOATTRANS_PYTHON  2) python= in launcher.local.txt  3) PATH
pyw = sh.ExpandEnvironmentStrings("%FLOATTRANS_PYTHON%")
If pyw = "%FLOATTRANS_PYTHON%" Then pyw = ""
If pyw <> "" Then
  If Not fso.FileExists(pyw) Then pyw = ""
End If
If pyw = "" Then pyw = ReadLocalPython(fso, dir)
If pyw = "" Then pyw = FindOnPath("pythonw.exe")

If pyw = "" Then
  MsgBox "pythonw.exe not found." & vbCrLf & vbCrLf & _
         "Please install Python 3.10+ and run: pip install -r requirements.txt" & vbCrLf & _
         "(or put pythonw.exe next to this script, or add python= to launcher.local.txt)", _
         16, "FloatTrans"
  WScript.Quit 1
End If

sh.Run """" & pyw & """ """ & dir & "\main.py""", 0, False

Function ReadLocalPython(fso, dir)
  Dim p, f, line
  ReadLocalPython = ""
  p = fso.BuildPath(dir, "launcher.local.txt")
  If Not fso.FileExists(p) Then Exit Function
  Set f = fso.OpenTextFile(p, 1, False)
  Do While Not f.AtEndOfStream
    line = Trim(f.ReadLine)
    If InStr(1, line, "python=", vbTextCompare) = 1 Then
      line = Trim(Mid(line, 8))
      If Left(line, 1) = """" Then line = Mid(line, 2)
      If Right(line, 1) = """" Then line = Left(line, Len(line) - 1)
      If line <> "" Then
        If fso.FileExists(line) Then ReadLocalPython = line
      End If
    End If
  Loop
  f.Close
End Function

Function FindOnPath(exe)
  Dim parts, f, full
  FindOnPath = ""
  parts = Split(sh.ExpandEnvironmentStrings("%PATH%"), ";")
  For Each f In parts
    If Len(Trim(f)) > 0 Then
      full = fso.BuildPath(Trim(f), exe)
      If fso.FileExists(full) Then
        FindOnPath = full
        Exit Function
      End If
    End If
  Next
End Function
