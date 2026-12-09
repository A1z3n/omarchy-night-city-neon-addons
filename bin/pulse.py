#!/usr/bin/env python3
"""Print audio levels and beats for the wallpaper aura.

Captures the default sink's monitor with parec, runs overlapping 2048-point
FFTs through FFTW and writes "level bass beat" at about 47 fps. `level` and
`bass` are 0..100, `beat` is 1 on frames where the bass rises sharply.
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
HOP = 1024
CHUNK_BYTES = HOP * CHANNELS * 4
BASS = (30, 160)
FULL = (40, 8000)
BAND_COUNT = 16
BAND_LOW = 40.0
BAND_HIGH = 12000.0
FLOOR_DB = -70.0
CEIL_DB = -20.0
# Visual envelopes: fast enough to follow the music, slow enough not to
# flicker. Time constants are in seconds.
LEVEL_ATTACK = 0.12
LEVEL_RELEASE = 0.45
BASS_ATTACK = 0.14
BASS_RELEASE = 0.55
# Spectrum bars: quicker than the glow so the ribbons read as music.
BAND_ATTACK = 0.06
BAND_RELEASE = 0.28
BEAT_REFRACTORY = 0.2

_fftw = ctypes.CDLL("libfftw3f.so.3")
_fftw.fftwf_malloc.restype = ctypes.c_void_p
_fftw.fftwf_malloc.argtypes = [ctypes.c_size_t]
_fftw.fftwf_free.argtypes = [ctypes.c_void_p]
_fftw.fftwf_plan_dft_r2c_1d.restype = ctypes.c_void_p
_fftw.fftwf_plan_dft_r2c_1d.argtypes = [
    ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint
]
_fftw.fftwf_execute.argtypes = [ctypes.c_void_p]

_in = _fftw.fftwf_malloc(4 * N)
_out = _fftw.fftwf_malloc(4 * 2 * (N // 2 + 1))
_plan = _fftw.fftwf_plan_dft_r2c_1d(N, _in, _out, 64)
_in_f = ctypes.cast(_in, ctypes.POINTER(ctypes.c_float))
_out_f = ctypes.cast(_out, ctypes.POINTER(ctypes.c_float))

_WINDOW = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (N - 1)) for i in range(N)]
_BIN_HZ = RATE / N
_BASS_BINS = (max(1, int(BASS[0] / _BIN_HZ)), max(1, int(BASS[1] / _BIN_HZ)))
_FULL_BINS = (max(1, int(FULL[0] / _BIN_HZ)), max(1, int(FULL[1] / _BIN_HZ)))
_SCALE = 2.0 / (N * 0.5)
_BAND_EDGES = [BAND_LOW * (BAND_HIGH / BAND_LOW) ** (i / BAND_COUNT) for i in range(BAND_COUNT + 1)]
_BAND_BINS = [
    (max(1, int(_BAND_EDGES[i] / _BIN_HZ)), max(2, int(_BAND_EDGES[i + 1] / _BIN_HZ)))
    for i in range(BAND_COUNT)
]
_BAND_TILT = [1.2 * i for i in range(BAND_COUNT)]
_DT = HOP / RATE
_A_LEVEL_UP = 1.0 - math.exp(-_DT / LEVEL_ATTACK)
_A_LEVEL_DOWN = 1.0 - math.exp(-_DT / LEVEL_RELEASE)
_A_BASS_UP = 1.0 - math.exp(-_DT / BASS_ATTACK)
_A_BASS_DOWN = 1.0 - math.exp(-_DT / BASS_RELEASE)
_A_BAND_UP = 1.0 - math.exp(-_DT / BAND_ATTACK)
_A_BAND_DOWN = 1.0 - math.exp(-_DT / BAND_RELEASE)

samples = [0.0] * N
level = 0.0
bass = 0.0
prev_bass = 0.0
bass_peak = 0.0
flux_avg = 0.0
last_beat = 0.0
bands = [0.0] * BAND_COUNT


def device():
    forced = os.environ.get("SPECTRUM_DEVICE", "").strip()
    if forced:
        return forced
    try:
        sink = subprocess.check_output(
            ["pactl", "get-default-sink"], text=True, timeout=2
        ).strip()
        return sink + ".monitor" if sink else "@DEFAULT_MONITOR@"
    except Exception:
        return "@DEFAULT_MONITOR@"


def open_stream(dev):
    return subprocess.Popen(
        [
            "parec",
            "--format=float32le",
            f"--rate={RATE}",
            f"--channels={CHANNELS}",
            "--latency-msec=15",
            f"--device={dev}",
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


def band_power(lo, hi):
    power = 0.0
    for k in range(lo, hi):
        re = _out_f[2 * k]
        im = _out_f[2 * k + 1]
        power += re * re + im * im
    return math.sqrt(power / max(1, hi - lo)) * _SCALE


def to_display(db):
    return min(1.0, max(0.0, (db - FLOOR_DB) / (CEIL_DB - FLOOR_DB)))


def main():
    global samples, level, bass, prev_bass, bass_peak, flux_avg, last_beat, bands
    out = sys.stdout
    proc = None
    dev = None
    last_check = 0.0
    while True:
        now = time.monotonic()
        if proc is not None and now - last_check > 10.0:
            last_check = now
            wanted = device()
            if wanted != dev:
                proc.kill()
                proc.wait()
                proc = None
        if proc is None:
            try:
                dev = device()
                proc = open_stream(dev)
                last_check = time.monotonic()
            except Exception:
                out.write("0 0 0 0 " + " ".join(["0"] * BAND_COUNT) + "\n")
                out.flush()
                time.sleep(0.04)
                continue
        buf = read_exact(proc.stdout, CHUNK_BYTES)
        if len(buf) < CHUNK_BYTES:
            proc.kill()
            proc.wait()
            proc = None
            out.write("0 0 0 0 " + " ".join(["0"] * BAND_COUNT) + "\n")
            out.flush()
            time.sleep(0.2)
            continue

        pcm = array.array("f")
        pcm.frombytes(bytes(buf))
        mono = [(pcm[i] + pcm[i + 1]) * 0.5 for i in range(0, len(pcm), 2)]
        samples = samples[HOP:] + mono

        for i in range(N):
            _in_f[i] = samples[i] * _WINDOW[i]
        _fftw.fftwf_execute(_plan)

        full_db = 20.0 * math.log10(band_power(*_FULL_BINS) + 1e-9)
        bass_db = 20.0 * math.log10(band_power(*_BASS_BINS) + 1e-9)
        full_value = to_display(full_db)
        # Bass is auto-ranged: loud tracks pin an absolute map at 1.0, and a
        # pinned low end has no transients left to detect kicks in.
        if bass_peak == 0.0:
            bass_peak = bass_db
        bass_peak = max(bass_db, bass_peak - 0.08)
        bass_value = min(1.0, max(0.0, (bass_db - (bass_peak - 26.0)) / 26.0))

        level += (full_value - level) * (_A_LEVEL_UP if full_value > level else _A_LEVEL_DOWN)
        bass += (bass_value - bass) * (_A_BASS_UP if bass_value > bass else _A_BASS_DOWN)

        flux = bass_value - prev_bass
        prev_bass = bass_value
        if flux < 0.0:
            flux = 0.0
        flux_avg = flux_avg * 0.95 + flux * 0.05

        for b in range(BAND_COUNT):
            lo, hi = _BAND_BINS[b]
            db = 20.0 * math.log10(band_power(lo, hi) + 1e-9) + _BAND_TILT[b]
            target = to_display(db)
            a = _A_BAND_UP if target > bands[b] else _A_BAND_DOWN
            bands[b] += (target - bands[b]) * a

        beat = 0
        punch = 0.0
        if (flux > max(0.06, flux_avg * 2.0)
                and now - last_beat > BEAT_REFRACTORY):
            beat = 1
            last_beat = now
            punch = min(1.0, max(0.0, (flux - 0.04) / 0.25))

        cols = [str(int(round(v * 100))) for v in bands]
        out.write(f"{int(round(level * 100))} {int(round(bass * 100))} {beat} {int(round(punch * 100))} " + " ".join(cols) + "\n")
        out.flush()


if __name__ == "__main__":
    try:
        main()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
