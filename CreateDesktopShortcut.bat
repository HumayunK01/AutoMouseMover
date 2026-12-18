@echo off
set "SCRIPT="%TEMP%\%RANDOM%-%RANDOM%_shortcut.vbs""
echo Set oWS = WScript.CreateObject("WScript.Shell") >> %SCRIPT%
echo sLinkFile = oWS.SpecialFolders("Desktop") ^& "\Windows Input Device Host.lnk" >> %SCRIPT%
echo Set oLink = oWS.CreateShortcut(sLinkFile) >> %SCRIPT%
echo oLink.TargetPath = "%~dp0WinInputHost.exe" >> %SCRIPT%
echo oLink.WorkingDirectory = "%~dp0" >> %SCRIPT%
echo oLink.IconLocation = "%~dp0WinInputHost.exe,0" >> %SCRIPT%
echo oLink.Description = "Windows Input Device Host" >> %SCRIPT%
echo oLink.Save >> %SCRIPT%
cscript /nologo %SCRIPT%
del %SCRIPT%
echo [SUCCESS] Shortcut "Windows Input Device Host" created on your Desktop!
pause
