from pathlib import Path

here = Path(__file__).resolve().parent
page = (here / "take-two.html").read_text(encoding="utf-8")
for key, source in [("STYLE", "take-two.css"), ("ENGINE", "audio-engine.js"), ("APP", "desk.js")]:
    token = "/*__" + key + "__*/"
    assert page.count(token) == 1
    page = page.replace(token, (here / source).read_text(encoding="utf-8"))
target = here.parent / "Take Two.html"
target.write_text(page, encoding="utf-8")
print(f"Packed {target.name}, {target.stat().st_size:,} bytes")
