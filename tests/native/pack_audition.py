"""Validate the four native music passes, then write the requested WAV."""

from __future__ import annotations

import argparse
import array
import math
import sys
import wave
from pathlib import Path


RATE = 48_000
FRAMES_PER_PASS = 177_600


def read_pass(run_dir: Path, pass_index: int) -> array.array:
    raw = (run_dir / f"pass-{pass_index}.pcm").read_bytes()
    expected_bytes = 2 * FRAMES_PER_PASS * 4
    if len(raw) != expected_bytes:
        raise AssertionError(
            f"pass {pass_index} has {len(raw)} bytes; expected {expected_bytes}"
        )
    data = array.array("f")
    data.frombytes(raw)
    if sys.byteorder == "big":
        data.byteswap()
    if len(data) != 2 * FRAMES_PER_PASS:
        raise AssertionError(f"pass {pass_index} has an invalid stereo sample count")
    if not all(math.isfinite(value) for value in data):
        raise AssertionError(f"pass {pass_index} contains a non-finite sample")
    return data


def rms(data: array.array, start: float, end: float) -> float:
    first = int(start * RATE)
    last = int(end * RATE)
    samples = data[2 * first : 2 * last]
    return math.sqrt(sum(value * value for value in samples) / len(samples))


def relative_error(actual: array.array, expected: array.array) -> float:
    numerator = sum((a - b) ** 2 for a, b in zip(actual, expected))
    denominator = max(1e-30, sum(value * value for value in expected))
    return math.sqrt(numerator / denominator)


def validate(run_dir: Path) -> tuple[array.array, array.array, array.array, array.array, float]:
    log_path = run_dir / "test.log"
    if not log_path.is_file() or "PASS all musical host phases" not in log_path.read_text(
        encoding="utf-8"
    ):
        raise AssertionError("REAPER did not report all four musical host phases passing")

    original, edited, delta, changed = (read_pass(run_dir, i) for i in range(1, 5))
    expected = array.array("f", (0.5 * (new - old) for old, new in zip(original, edited)))
    err = relative_error(delta, expected)
    assert err < 0.0002, (err, "difference output")
    assert rms(delta, 0.2, 1.1) < 1e-6
    assert rms(delta, 1.4, 1.9) > 0.013
    assert rms(changed, 0.2, 1.1) < 1e-6
    assert rms(changed, 1.4, 1.9) > 0.045
    first = int(1.4 * RATE) * 2
    last = int(1.9 * RATE) * 2
    assert relative_error(changed[first:last], edited[first:last]) < 0.001
    return original, edited, delta, changed, err


def write_demo(
    takes: tuple[array.array, array.array, array.array, array.array], output_path: Path
) -> None:
    peak = max(max(map(abs, take)) for take in takes)
    scale = 0.86 / peak
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(RATE)
        for take in takes:
            samples = array.array("h", (round(scale * 32767 * value) for value in take))
            if sys.byteorder == "big":
                samples.byteswap()
            output.writeframes(samples.tobytes())
            output.writeframes(bytes(round(0.3 * RATE) * 4))

    with wave.open(str(output_path), "rb") as result:
        if (
            result.getnframes() != 16 * RATE
            or result.getnchannels() != 2
            or result.getframerate() != RATE
        ):
            raise AssertionError("generated WAV has an unexpected format or duration")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    takes = validate(args.run_dir.resolve())
    output_path = args.output.resolve()
    write_demo(takes[:4], output_path)
    print(
        f"{output_path}: 16 s stereo, 48 kHz. Relative residual error "
        f"{takes[4]:.2g}; unchanged sections are silent and the changed section matches."
    )


if __name__ == "__main__":
    main()
