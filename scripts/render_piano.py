"""Render reference notes with a sample-free, struck-string model at 48 kHz.

Each row in listening/piano.json gives onset and key-up in frames, MIDI
pitch and velocity. Simultaneous notes share the same first frame.
"""
from functools import lru_cache
import json
from pathlib import Path
import numpy as np
from scipy import signal
from build_chopin_test import write_clip

RATE = 48000
ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=48)
def string(pitch):
    f = 440 * 2**((pitch-69)/12)
    t = np.arange(round(4*RATE))/RATE
    stiffness = .00015 + .00012*(f/550)**1.45
    loss = .46 + .0021*f
    # Two slightly detuned unisons beat more slowly near the bass break.
    beating = np.cos(np.pi*t*(.13+.00105*f))
    body = np.zeros_like(t)
    edge = np.zeros_like(t)
    for n in range(1, min(23,int(11000/f)+1)):
        hz = n*f*np.sqrt((1+stiffness*n*n)/(1+stiffness))
        amp = np.sin(n*np.pi/8.3) / (n**1.23)
        partial = amp*np.sin(2*np.pi*hz*t)*np.exp(-(loss+.4*(n-1)+.045*n*n)*t)
        if n<=3:
            body += partial
        else:
            edge += partial
    hammer = (1-np.exp(-t/.0018))
    return body*hammer*(.76+.24*beating),edge*hammer


def synthesize(score):
    wave = np.zeros(score['frames'])
    for start,end,pitch,velocity in score['notes']:
        base,bright = string(pitch)
        length = min(len(base),len(wave)-start,end-start+round(.42*RATE))
        strength = velocity/80
        part = (base[:length]+strength*bright[:length]) * strength**1.48
        release = end-start
        if release<length:
            part[release:] *= np.exp(-np.arange(length-release)/(.055*RATE))
        wave[start:start+length] += part
    # A short, deterministic room tail with sparse early reflections.
    impulse = np.zeros(round(.65*RATE))
    impulse[0] = 1
    for delay,amount in ((.012,.09),(.023,-.055),(.039,.042)):
        impulse[round(delay*RATE)] = amount
    seed = np.random.default_rng(4420)
    t = np.arange(len(impulse))/RATE
    impulse += seed.normal(size=len(t))*.0025*(t>.026)*np.exp(-t/.13)
    wave = signal.fftconvolve(wave,impulse)[:len(wave)]
    wave[-2400:] *= np.linspace(1,0,2400)
    return np.rint(wave*min(28900/np.max(abs(wave)),2490/wave.std())).astype('<i2')


if __name__=='__main__':
    scores = json.loads((ROOT/'listening/piano.json').read_text())
    for key,score in scores.items():
        write_clip(key,synthesize(score),RATE)
    print('Piano clips rebuilt',len(scores))
