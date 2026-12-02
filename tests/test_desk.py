import array
import io
import math
import os
import wave
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent
URL = (ROOT.parent / "Take Two.html").as_uri()
RATE = 48000
LAG = .137
PULSES = [.111, .386, .932, 1.027, 1.384, 1.955, 2.15, 2.65]

def fixture(name, delay, amplitude, silent=False):
    data = array.array("h")
    for i in range(round(RATE*(3+delay))):
        t = i/RATE-delay
        val = 0
        if not silent:
            for j, strike in enumerate(PULSES):
                dt = t-strike
                if 0 <= dt < .17:
                    val += amplitude * (1+j*.06) * math.exp(-dt/.038) * math.sin(2*math.pi*(240+17*j)*dt)
        val = round(32767*val)
        data.extend([val, -val])  # Opposite polarity verifies that analysis preserves stereo energy.
    bio = io.BytesIO()
    with wave.open(bio,"wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(data.tobytes())
    return {"name":name,"mimeType":"audio/wav","buffer":bio.getvalue()}

def app_tests(browser):
    ctx = browser.new_context(viewport={"width":1180,"height":820}, device_scale_factor=1, offline=True)
    page=ctx.new_page()
    errors=[]
    requests=[]
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request",lambda req: requests.append(req.url))
    page.goto(URL)
    page.wait_for_function("tracks.every(Boolean) && region.length>10")
    if os.getenv("TAKE_TWO_SCREENSHOTS"):
        page.screenshot(path=str(Path(os.environ["TAKE_TWO_SCREENSHOTS"])/"desktop.png"))
    assert page.locator("#listen0").get_attribute("aria-pressed")=="true"
    page.click("#help")
    assert page.locator("#manual").is_visible()
    page.keyboard.press("Escape")
    page.click("#play")
    page.wait_for_function("playing && position()>.12")
    p1=page.evaluate("position()")
    page.keyboard.press("b")
    assert page.get_by_role("button",name="B Comparison").get_attribute("aria-pressed")=="true"
    assert page.evaluate("position()")>=p1
    page.click("#play")
    assert not page.evaluate("playing")
    page.set_viewport_size({"width":360,"height":780})
    if os.getenv("TAKE_TWO_SCREENSHOTS"):
        page.screenshot(path=str(Path(os.environ["TAKE_TWO_SCREENSHOTS"])/"mobile.png"),full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width":1180,"height":820})
    a=fixture("Reference.wav",0,.15)
    b=fixture("Render.wav",LAG,.3)
    page.locator("#file0").set_input_files(a)
    page.wait_for_function("tracks[0]?.name==='Reference.wav' && tracks[1]===null")
    assert page.locator("#listen1").is_disabled()
    page.locator("#file1").set_input_files(b)
    page.wait_for_function("tracks[1]?.name==='Render.wav'")
    page.click("#align")
    page.wait_for_function("!document.querySelector('#align').disabled")
    ms=page.locator("#offset").input_value()
    print("Detected delay",ms,"ms.",page.locator("#gainText").inner_text(), flush=True)
    assert abs(int(ms)-137)<=1,ms
    assert abs(page.evaluate("gains[1]")-.5)<.0003
    assert "6.0 dB" in page.locator("#gainText").inner_text()
    page.locator("#match").uncheck()
    assert page.evaluate("gains") == [1,1]
    page.locator("#match").check()
    plot=page.locator("#plot").bounding_box()
    def point(f):
        return (plot["x"]+plot["width"]*f,plot["y"]+plot["height"]*.5)
    page.mouse.move(*point(.2));page.mouse.down();page.mouse.move(*point(.4),steps=5);page.mouse.up()
    assert page.evaluate("looping && Math.abs(loopIn-.6)<.01 && Math.abs(loopOut-1.2)<.01")
    page.click("#play")
    page.wait_for_function("playing && ctx.currentTime-startAt>.8")
    assert page.evaluate("position()>=loopIn && position()<loopOut")
    page.keyboard.press("b")
    assert page.evaluate("selected===1 && nodes.every(n=>n.source.loop)")
    assert abs(page.evaluate("nodes[1].source.loopStart-nodes[0].source.loopStart")-.137)<.0011
    page.click("#play");page.click("#loop")
    page.locator("#offset").fill("-100")
    page.locator("#offset").press("Enter")
    assert page.evaluate("region.skips[0]===.1 && region.skips[1]===0 && Math.abs(region.length-2.9)<.001")
    page.locator("#offset").fill("100000")
    page.locator("#offset").press("Enter")
    assert page.locator("#offset").input_value()=="-100"
    page.locator("#offset").fill("137");page.locator("#offset").press("Enter")
    # Exercise the actual player against an offline renderer. Compare every output
    # sample for A and B over a 150 ms phrase that wraps six times.
    rendered=page.evaluate("""async () => {
      pause();
      const original=ctx; const chunks=[];
      for (const k of [0,1,2]) {
        ctx=new OfflineAudioContext(2,48000,48000);
        selected=k; loopIn=.09;loopOut=.24;looping=true;startSources(loopIn);
        const rendered=await ctx.startRendering();
        chunks.push(rendered.getChannelData(0).slice());
        endSources();
      }
      ctx=original;looping=false;head=0;loopUI();select(0);playbackUI();
      let difference=0,signal=0,deltaEnergy=0;
      for(let i=0;i<chunks[0].length;i++) {
        difference+=(chunks[0][i]-chunks[1][i])**2;signal+=chunks[0][i]**2;deltaEnergy+=chunks[2][i]**2;
      }
      return {signal, residualDb:10*Math.log10(difference/signal),deltaRatio:deltaEnergy/difference};
    }""")
    print("Actual Web Audio loop render",rendered,flush=True)
    assert rendered["signal"]>2 and rendered["residualDb"] < -32
    assert abs(rendered["deltaRatio"]-.25)<.005
    page.locator("#file1").set_input_files(fixture("Silence.wav",0,0,True))
    page.wait_for_function("tracks[1]?.name==='Silence.wav'")
    assert page.evaluate("gains[0]===1 && gains[1]===1")
    page.click("#align");page.wait_for_function("!document.querySelector('#align').disabled")
    assert "No clear match" in page.locator("#alignText").inner_text()
    page.locator("#file1").set_input_files({"name":"Broken.wav","mimeType":"audio/wav","buffer":b"bad data"})
    page.wait_for_function("document.querySelector('#feedback').textContent.includes('Couldn’t read')")
    assert page.evaluate("tracks[1].name==='Silence.wav'")
    assert not errors,errors
    assert all(x.startswith("file:") or x.startswith("data:") for x in requests),requests
    print("PASS offline demo, transport, keyboard, narrow viewport, audio import, level match, signed alignment, loop playback and switch, RMS null, silence, bad file, no network.",flush=True)
    ctx.close()

if __name__=="__main__":
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True, executable_path=os.environ.get("BROWSER_EXE"), args=["--autoplay-policy=no-user-gesture-required"])
        try:app_tests(browser)
        finally:browser.close()
