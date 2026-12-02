"""Create the isolated four-pass REAPER music-print profile."""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path


HERE = Path(__file__).resolve().parent
FIXTURE_PATH = HERE / "native_fixture.py"
spec = importlib.util.spec_from_file_location("native_fixture", FIXTURE_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Could not load fixture helper: {FIXTURE_PATH}")
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def _install_demo_source(root: Path) -> None:
    (root / "Effects" / "DemoSource.jsfx").write_text(
        """desc:Afterimage demo source
options:gmem=AfterimageMusicalPrint
in_pin:L
in_pin:R
out_pin:L
out_pin:R
@init
notes=0;notes[0]=62;notes[1]=69;notes[2]=72;notes[3]=65;
notes[4]=58;notes[5]=65;notes[6]=69;notes[7]=72;
function hz(n) (440*2^((n-69)/12););
function key(n,t,life) local(w,env) (
  w=2*$pi*hz(n)*t;env=(1-exp(-t/.004))*exp(-t/life);
  env*(sin(w)+.3*sin(2.0009*w)*exp(-t/.24)+.1*sin(3.003*w)*exp(-t/.13))
);
@block
first=floor(play_position*srate+.5);idx=0;stage=gmem[0];
@sample
t=(first+idx)/srate-1.75; idx+=1;
l=r=0;j=0;
loop(8,
  pos=t-.08-.38*j;
  pos>=0 && pos<2.7 ? (
    p=.19*key(notes[j],pos,.35);pan=.36+.08*(j%4);
    l+=p*(1-pan);r+=p*pan;
    j%4==0 ? (
      bass=.12*key(notes[j]-24,pos,.62);l+=.55*bass;r+=.45*bass;
    );
  );
  j+=1;
);
stage>=2 ? (
  v=0;j=0;
  loop(2,
    pos=t-1.22-j*.45;
    pos>=0 && pos<.64 ? (
      env=min(1,pos/.055)*min(1,(.64-pos)/.16);
      phase=2*$pi*hz(j?72:74)*pos + .14*(1-cos(2*$pi*5*pos));
      v+=env*.097*(sin(phase)+.32*sin(2*phase)+.16*sin(3*phase)+.11*sin(4*phase)+.07*sin(5*phase));
    );j+=1;
  );
  l+=v*.81;r+=v*.92;
);
spl0=l;spl1=r;
""",
        encoding="utf-8",
    )
    (root / "Effects" / "DemoPrint.jsfx").write_text(
        """desc:Afterimage demo print
options:gmem=AfterimageMusicalPrint
in_pin:L
in_pin:R
out_pin:L
out_pin:R
@block
frame=floor((play_position-1.75)*srate+.5);
@sample
(play_state&1) && frame>=0 && frame<3.7*srate ? (
  n=64+frame*2;gmem[n]=spl0;gmem[n+1]=spl1;gmem[1]=max(gmem[1],frame+1);
);
frame+=1;
spl0=spl1=0;
""",
        encoding="utf-8",
    )


def create_demo(install_cache_dir: Path | None = None) -> Path:
    root = fixture.create_base_profile("demo", install_cache_dir)
    _install_demo_source(root)
    template = (HERE / "demo.lua").read_text(encoding="utf-8")
    runner = template.replace("__ROOT__", fixture._lua_string(root.as_posix()))
    (root / "runner.lua").write_text(runner, encoding="utf-8")
    return root


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create",))
    parser.add_argument("--install-cache-dir", type=Path)
    args = parser.parse_args()
    print(create_demo(args.install_cache_dir))


if __name__ == "__main__":
    main()
