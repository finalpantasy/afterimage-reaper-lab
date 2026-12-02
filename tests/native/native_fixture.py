"""Create a clean, isolated REAPER profile for the native stereo test."""

from __future__ import annotations

import argparse
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BUILD_ROOT = PROJECT_ROOT / "build" / "native-reaper"


def _run_directory(kind: str) -> Path:
    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = BUILD_ROOT / f"{kind}-{stamp}-{uuid.uuid4().hex[:12]}"
    run_dir.mkdir()
    return run_dir


def _lua_string(value: str) -> str:
    return json.dumps(value.replace("\\", "/"))


def create_base_profile(kind: str, install_cache_dir: Path | None = None) -> Path:
    """Create the private REAPER resource directory used by one run."""
    plugin = PROJECT_ROOT / "effects" / "Afterimage.jsfx"
    if not plugin.is_file():
        raise FileNotFoundError(f"Expected the packaged effect at {plugin}")

    root = _run_directory(kind)
    effects = root / "Effects"
    effects.mkdir()
    (root / "empty-vst").mkdir()
    shutil.copyfile(plugin, effects / "Afterimage.jsfx")
    if install_cache_dir is not None:
        for name in ("reaper-install-rev.txt", "reaper-vstplugins64.ini"):
            source = install_cache_dir / name
            if source.is_file():
                shutil.copyfile(source, root / name)

    settings = (
        "[REAPER]\n"
        "vst_scan=0\n"
        f"vstpath64={(root / 'empty-vst').as_posix()}\n"
        "splash=0\n"
        "loadlastproj=0\n"
        "autosaveint=0\n"
        "showdevonstartup=0\n"
        "lastproject=\n"
        f"defsavepath={root.as_posix()}\n"
        "[audioconfig]\n"
        "mode=4\n"
        "dummy_srate=48000\n"
        "dummy_blocksize=256\n"
    )
    (root / "reaper.ini").write_text(settings, encoding="utf-8")
    (root / "native-harness.rpp").write_text(
        '<REAPER_PROJECT 0.1 "7.0" 0\n>\n', encoding="utf-8"
    )
    return root


def install_test_effects(root: Path) -> None:
    effects = root / "Effects"
    common = """
options:gmem=AfterimageNativeTest
in_pin:L
in_pin:R
out_pin:L
out_pin:R
@block
  i=0;
  first = floor(play_position*srate+.5);
  phase=gmem[0];
@sample
  t=(first+i)/srate-1.75; i+=1;
"""
    signal = """
  base = .17*sin(2*$pi*331*t)+.09*sin(2*$pi*527*t);
  base_r = -.6*base;
  window = t>=.72 && t<1.09 && phase>=3;
  add_l = window*.11*sin(2*$pi*719*t);
  add_r = window*.07*cos(2*$pi*613*t);
"""
    source = (
        "desc:Afterimage test source\n"
        + common
        + signal
        + "spl0=(phase<7)*(base+add_l); spl1=(phase<7)*(base_r+add_r);\n"
    )
    meter = """desc:Afterimage test meter
""" + common + signal + """
  checking = (t>.28 && t<.50) || (t>.87 && t<1.01);
  phase>0 && (play_state & 1) && checking ? (
    idx=16*phase;
    phase==1 ? (ex_l=base; ex_r=base_r;)
    : phase==2 ? (ex_l=0;ex_r=0;)
    : phase==3 ? (ex_l=.5*add_l; ex_r=.5*add_r;)
    : phase==4 ? (ex_l=base;ex_r=base_r;)
    : phase==5 ? (ex_l=window*(base+add_l);ex_r=window*(base_r+add_r);)
    : phase==6 ? (ex_l=base+add_l; ex_r=base_r+add_r;)
    : phase==7 ? (ex_l=base; ex_r=base_r;)
    : phase==8 ? (ex_l=-.5*base; ex_r=-.5*base_r;)
    : (ex_l=0; ex_r=0;);
    gmem[idx+1]+=1;
    gmem[idx+2]+=(spl0-ex_l)^2+(spl1-ex_r)^2;
    gmem[idx+3]+=ex_l^2+ex_r^2;
    gmem[idx+4]+=spl0^2+spl1^2;
  );
  spl0=spl1=0;
"""
    (effects / "TestSource.jsfx").write_text(source, encoding="utf-8")
    (effects / "TestMeter.jsfx").write_text(meter, encoding="utf-8")


def install_runner(root: Path) -> None:
    template = Path(__file__).with_name("native_test.lua").read_text(encoding="utf-8")
    runner = template.replace("__ROOT__", _lua_string(root.as_posix()))
    (root / "runner.lua").write_text(runner, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create",))
    parser.add_argument("kind", choices=("test",))
    parser.add_argument("--install-cache-dir", type=Path)
    args = parser.parse_args()

    root = create_base_profile(args.kind, args.install_cache_dir)
    install_test_effects(root)
    install_runner(root)
    print(root)


if __name__ == "__main__":
    main()
