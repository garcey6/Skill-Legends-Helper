Option Explicit
Dim shell, fs, folder, exe, link
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
folder = fs.GetParentFolderName(WScript.ScriptFullName)
exe = fs.BuildPath(folder, "XuanJiHelper.exe")
If Not fs.FileExists(exe) Then
    MsgBox "请先完整解压助手，再从解压目录创建快捷方式。", 48, "选技大乱斗助手"
    WScript.Quit 1
End If
Set link = shell.CreateShortcut(fs.BuildPath(shell.SpecialFolders("Desktop"), "选技大乱斗助手.lnk"))
link.TargetPath = exe
link.Arguments = ""
link.WorkingDirectory = folder
link.IconLocation = exe & ",0"
link.Description = "选技大乱斗 · 浮窗助手"
link.WindowStyle = 1
link.Save
shell.Run Chr(34) & exe & Chr(34), 1, False
