import os
import winshell
from win32com.client import Dispatch

def create_shortcut():
    desktop = winshell.desktop()
    path = os.path.join(desktop, "CommSafe.lnk")
    # Use pythonw to hide the console for the launcher
    python_path = os.path.join(os.path.dirname(os.sys.executable), "pythonw.exe")
    launcher_path = os.path.abspath("launcher.py")
    
    shell = Dispatch('WScript.Shell')
    shortcut = shell.CreateShortCut(path)
    shortcut.Targetpath = python_path
    shortcut.Arguments = f'"{launcher_path}"'
    shortcut.WorkingDirectory = os.path.abspath(".")
    shortcut.IconLocation = os.path.abspath("static/img/favicon.ico")
    shortcut.Description = "CommSafe Community Safety Network"
    shortcut.save()
    print(f"Shortcut created on Desktop: {path}")

if __name__ == "__main__":
    try:
        import winshell
        from win32com.client import Dispatch
    except ImportError:
        print("Installing required library for shortcuts...")
        import subprocess
        subprocess.check_call([os.sys.executable, "-m", "pip", "install", "pywin32", "winshell"])
        print("Please run this script again to finalize the shortcut.")
        os.sys.exit(0)
    
    create_shortcut()
