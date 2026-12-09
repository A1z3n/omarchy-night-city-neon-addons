#!/usr/bin/env python3
"""Print a five-band spectrum of what is playing, one line per frame.

Reads the default sink's monitor through parec, runs an FFT with FFTW, and
writes five 0..100 integers per line at roughly 23 fps for the bar widget.
"""

import array
import ctypes
import math
import os
import subprocess
import sys
import time

RATE = 48000
CHANNELS = 2
N = 2048
FRAME_BYTES = N * CHANNELS * 4
BANDS = ((40, 120), (120, 320), (320, 900), (900, 2500), (2500, 9000))
FLOOR_DB = -72.0
CEIL_DB = -18.0
ATTACK = 1.0
RELEASE = 0.72

_fftw = ctypes.CDLL("libfftw3f.so.3")
_fftw.fftwf_malloc.restype = ctypes.c_void_p
_fftw.fftwf_malloc.argtypes = [ctypes.c_size_t]
_fftw.fftwf_free.argtypes = [ctypes.c_void_p]
_fftw.fftwf_plan_dft_r2c_1d.restype = ctypes.c_void_p
_fftw.fftwf_plan_dft_r2c_1d.argtypes = [
    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
]
_fftw.fftwf_execute.argtypes = [ctypes.c_void_p]
_fftw.fftwf_destroy_plan.argtypes = [ctypes.c_void_p]

_in = _fftw.fftwf_malloc(4 * N)
_out = _fftw.fftwf_malloc(4 * 2 * (N // 2 + 1))
_plan = _fftw.fftwf_plan_dft_r2c_1d(N, _in, _out, 64)
_in_f = ctypes.cast(_in, ctypes.POINTER(ctypes.c_float))
_out_f = ctypes.cast(_out, ctypes.POINTER(ctypes.c_float))

_WINDOW = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (N - 1)) for i in range(N)]
_BIN_HZ = RATE / N
_BANDS = [
    (max(1, int(lo / _BIN_HZ)), max(1, int(hi / _BIN_HZ)))
    for lo, hi in BANDS
]
# The mix of playback is often mastered with a strong low end; lift the high
# bands a little so the bars move together instead of the bass pinning the
# first one.
_TILT_DB = (0.0, 2.0, 4.0, 6.0, 8.0)

levels = [0.0] * len(_BANDS)


def default_device():
    device = os.environ.get("SPECTRUM_DEVICE", "").strip()
    if device:
        return device
    try:
        sink = subprocess.check_output(
            ["pactl", "get-default-sink"], text=True, timeout=2
        ).strip()
        return sink + ".monitor" if sink else "@DEFAULT_MONITOR@"
    except Exception:
        return "@DEFAULT_MONITOR@"


def open_stream(device=None):
    device = device or default_device()
    return subprocess.Popen(
        [
            "parec",
            "--format=float32le",
            f"--rate={RATE}",
            f"--channels={CHANNELS}",
            "--latency-msec=20",
            f"--device={device}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )


def read_exact(stream, size):
    buf = bytearray()
    while len(buf) < size:
        chunk = stream.read(size - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return buf


def analyse(samples):
    for i in range(N):
        _in_f[i] = samples[i] * _WINDOW[i]
    _fftw.fftwf_execute(_plan)
    scale = 2.0 / (N * 0.5)
    line = []
    for b, (lo, hi) in enumerate(_BANDS):
        power = 0.0
        for k in range(lo, hi):
            re = _out_f[2 * k]
            im = _out_f[2 * k + 1]
            power += re * re + im * im
        power /= max(1, hi - lo)
        power = math.sqrt(power) * scale
        db = 20.0 * math.log10(power + 1e-9) + _TILT_DB[b]
        value = (db - FLOOR_DB) / (CEIL_DB - FLOOR_DB)
        value = min(1.0, max(0.0, value))
        if value > levels[b]:
            levels[b] = value
        else:
            levels[b] = levels[b] * RELEASE
        if levels[b] < 0.02:
            levels[b] = 0.0
        line.append(str(int(round(levels[b] * 100))))
    return " ".join(line)


def idle():
    for b in range(len(levels)):
        levels[b] = levels[b] * 0.55
        if levels[b] < 0.02:
            levels[b] = 0.0
    return " ".join(str(int(round(v * 100))) for v in levels)


def main():
    out = sys.stdout
    proc = None
    device = None
    last_check = 0.0
    while True:
        now = time.monotonic()
        # Follow the default sink: switching to headphones or HDMI mid-track
        # should move the capture with it instead of going silent.
        if proc is not None and now - last_check > 10.0:
            last_check = now
            wanted = default_device()
            if wanted != device:
                proc.kill()
                proc.wait()
                proc = None
        if proc is None:
            try:
                device = default_device()
                proc = open_stream(device)
                last_check = time.monotonic()
            except Exception:
                out.write(idle() + "\n")
                out.flush()
                time.sleep(0.04)
                continue
        buf = read_exact(proc.stdout, FRAME_BYTES)
        if len(buf) < FRAME_BYTES:
            proc.kill()
            proc.wait()
            proc = None
            out.write(idle() + "\n")
            out.flush()
            time.sleep(0.2)
            continue
        pcm = array.array("f")
        pcm.frombytes(bytes(buf))
        # Mix to mono; a window of N samples is enough for 40 Hz resolution.
        mono = [(pcm[i] + pcm[i + 1]) * 0.5 for i in range(0, len(pcm), 2)]
        out.write(analyse(mono) + "\n")
        out.flush()


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
