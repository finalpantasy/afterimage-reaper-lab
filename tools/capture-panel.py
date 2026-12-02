"""Capture the real floating JSFX panel in an isolated, muted Windows REAPER."""
import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from PIL import ImageGrab

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reaper",type=Path,required=True)
    parser.add_argument("--effect",choices=["Afterimage","Handoff","Tail Ledger"],required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if os.name!="nt": parser.error("This host-window capture requires Windows.")
    exe=args.reaper.resolve(strict=True)
    tools=Path(__file__).resolve().parent
    repo=tools.parent
    scratch=repo/"build";scratch.mkdir(exist_ok=True)
    profile=Path(tempfile.mkdtemp(prefix="panel-",dir=scratch))
    fx=profile/"Effects";fx.mkdir()
    shutil.copyfile(repo/"effects"/(args.effect+".jsfx"),fx/(args.effect+".jsfx"))
    shutil.copyfile(tools/"panel-source.jsfx",fx/"panel-source.jsfx")
    # The version marker skips first-run migration. The copied catalog avoids
    # rescanning other VST plug-ins. Neither file leaves this disposable profile.
    for basename in ("reaper-install-rev.txt","reaper-vstplugins64.ini"):
        local=exe.parent/basename
        if local.is_file():shutil.copyfile(local,profile/basename)
    (profile/"empty-vst").mkdir()
    ini=profile/"reaper.ini"
    ini.write_text("[REAPER]\nsplash=0\nloadlastproj=0\nshowdevonstartup=0\nvstpath64="+str(profile/"empty-vst")+"\n[audioconfig]\nmode=4\ndummy_srate=48000\ndummy_blocksize=256\n",encoding="utf8")
    project=profile/"panel.rpp";project.write_text('<REAPER_PROJECT 0.1 "7.0" 0\n>\n')
    script=profile/"runner.lua"
    script.write_text((tools/"capture-panel.lua").read_text(encoding="utf8").replace("__ROOT__",profile.as_posix()).replace("__TARGET__",args.effect),encoding="utf8")
    startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
    host=subprocess.Popen([str(exe),"-newinst","-nosplash","-noactivate","-cfgfile",str(ini),str(project),str(script)],cwd=profile,startupinfo=startup,creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    try:
        deadline=time.monotonic()+85
        ready=profile/"panel-hwnd"
        while not ready.exists() and time.monotonic()<deadline:
            if (profile/"error").exists():raise RuntimeError((profile/"error").read_text())
            if host.poll() is not None:raise RuntimeError("Host closed before opening the effect")
            time.sleep(.2)
        if not ready.exists():raise TimeoutError("Effect window did not open")
        raw=ready.read_text()
        match=re.search(r"(?:0x)?([0-9a-fA-F]{5,})\s*$",raw)
        if not match:raise RuntimeError("Unrecognized REAPER window handle: "+raw)
        hwnd=int(match.group(1),16)
        time.sleep(.65)
        user=ctypes.windll.user32
        pid=wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
        if pid.value!=host.pid:raise RuntimeError("Window does not belong to the isolated host")
        children=[]
        callback=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HWND,wintypes.LPARAM)
        @callback
        def record(child,_):
            kind=ctypes.create_unicode_buffer(100);user.GetClassNameW(child,kind,100)
            bounds=wintypes.RECT();user.GetClientRect(child,ctypes.byref(bounds))
            if bounds.right>=200 and bounds.bottom>=90:
                children.append((kind.value,bounds.right,bounds.bottom,child))
            return True
        user.EnumChildWindows(hwnd,record,0)
        print("Panel surfaces:",[(name,w,h) for name,w,h,_ in children],flush=True)
        # Prefer the JS graphics canvas to the surrounding host controls.
        candidates=[row for row in children if "gfx" in row[0].lower()]
        target=candidates[-1][3] if candidates else hwnd
        shot=ImageGrab.grab(window=target).convert("RGB")
        if max(shot.convert("L").getextrema())-min(shot.convert("L").getextrema())<48:raise RuntimeError("Captured window is blank")
        args.output.parent.mkdir(parents=True,exist_ok=True)
        shot.save(args.output,"PNG")
        print("Captured",args.effect,shot.size,"at",args.output)
        (profile/"captured").touch()
        try:host.wait(timeout=8)
        except subprocess.TimeoutExpired:pass
    finally:
        if host.poll() is None:host.kill();host.wait(timeout=5)

if __name__=="__main__":main()
