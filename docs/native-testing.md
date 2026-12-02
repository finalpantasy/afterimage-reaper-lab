# Native REAPER validation

The native harness checks the packaged JSFX inside REAPER using a fresh profile for each run. It uses Python's standard library and the built in REAPER JSFX engine; it does not install anything or read the normal REAPER resource profile.

## Requirements

- Windows with REAPER already installed.
- Python 3 available as `python` on `PATH`.
- The path to `reaper.exe`, supplied with `-ReaperExe` or the `REAPER_EXE` environment variable.

## Run the native test

From the `Afterimage-REAPER-Lab` directory in PowerShell:

```powershell
$env:REAPER_EXE = 'C:\path\to\reaper.exe'
.\tests\native\run-native.ps1 -Action test
```

The test prints nine phase results and passes only when every phase records enough stereo frames and its measured audio error is below the original oracle threshold.
The runner opens a generated blank project in the isolated profile so REAPER can save and exit cleanly after the assertions.

## Regenerate the listening demo

Pass the destination explicitly. This example writes `media/afterimage-demo.wav`:

```powershell
.\tests\native\run-native.ps1 -Action demo -OutputPath .\media\afterimage-demo.wav
```

The four-pass music generator prints the original, edited, difference, and changed-moments passes. The packer checks the REAPER success log, all four PCM files, finite samples, the difference residual, silent unchanged sections, and the changed section before writing the WAV. A failed REAPER run or audio assertion does not write the requested output. The finished file is 16 seconds, stereo, 48 kHz.

## Run profiles

Each invocation creates a new directory under `build/native-reaper/` and leaves its REAPER log and generated PCM there for inspection. The profile contains the packaged effect, test JSFX, a minimal `reaper.ini`, and a generated blank project; the runner verifies both REAPER paths before saving. The default audio device is REAPER's dummy device at 48 kHz.

The harness uses only JSFX included in the run profile, so it does not need a REAPER install marker or VST scan cache. A first run can still take longer if REAPER scans installed system plug-ins. To speed that up, opt in to copying only `reaper-install-rev.txt` and `reaper-vstplugins64.ini` from beside the selected executable into that run's profile:

```powershell
.\tests\native\run-native.ps1 -Action test -UseInstallCache
```

That switch is optional, reads no other files from the executable directory, and does not add either file to the package. Without it, the harness still runs and allows up to four minutes for REAPER startup, audio, and shutdown.
