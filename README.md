# Afterimage REAPER Lab

![Afterimage REAPER Lab. The captured piano phrase, edited phrase, and isolated difference drawn from the listening demo.](media/readme-cover.png)

Capture a phrase in REAPER, change one note, and replay it. **Afterimage** can play just that note’s contribution, or let you hear the full mix during the moments the edit affected.

**[Download the latest release](https://github.com/finalpantasy/afterimage-reaper-lab/releases/latest/download/Afterimage-REAPER-Lab.zip)** · [Hear the 16-second demo](media/afterimage-demo.wav) · [Installation](docs/afterimage.md) · [Support the lab on Ko-fi](https://ko-fi.com/finalpantasy)

![Afterimage in REAPER with an orange band marking the added part and Changed moments selected](media/afterimage.png)

## Afterimage

Open **Options → Show REAPER resource path** and copy the plug-in into the **Effects** folder. Press **F5** in the FX browser and insert **Afterimage - phrase change monitor** after the processing you want to compare. Click **Arm new pass** before playback, play a phrase, and stop. Replay from the same position after your edit. [Plug-in](effects/Afterimage.jsfx) · [Capture instructions](docs/afterimage.md)

| Monitor | What you hear |
| --- | --- |
| Current | The live mix |
| Remembered | The captured stereo phrase in its original position |
| Difference | The live mix minus the captured pass, played at half gain |
| Changed moments | The live mix while the difference exceeds your threshold |

The [16-second listening demo](media/afterimage-demo.wav) was recorded from the effect in REAPER. The piano starts at **0:00**. A higher part joins it at **0:04**. At **0:08**, Difference isolates the addition. At **0:12**, Changed moments lets you hear it against the piano.

## Take Two

Download [Take Two.html](Take%20Two.html) and open it in a browser. Drop in two exported takes to compare them at the same playback position. Drag over a phrase to loop it. Auto-align estimates a timing offset, level matching compensates for average signal power, and **Δ Difference** plays the residual. The audio stays in the browser.

![Take Two comparing the felt piano and brighter render in the running application](media/take-two.png)

## Verification

Afterimage was exercised in a muted REAPER 7.86 session at 48 kHz. Nine stereo playback passes checked capture, cancellation, an added tone, recall, changed-moment gating, and a deleted passage. The listening demo uses a fresh capture and four separate playback passes.

The browser check imports an inverted-stereo test signal and a copy delayed by 137 ms at twice the amplitude. It exercises the controls, measures audio from the Web Audio renderer across repeated loop wraps, and checks the difference signal. To run it locally, install Python and run the following from the checkout.

```sh
python web/build.py
python -m pip install playwright==1.51.0
python -m playwright install chromium
python tests/test_desk.py
```

## Support the lab

If Afterimage saves you a mix bounce or helps you hear an edit you were unsure about, you can buy me a coffee. The plug-ins and listening desk are free to download. [Support finalpantasy on Ko-fi](https://ko-fi.com/finalpantasy)
