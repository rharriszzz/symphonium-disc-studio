"""Physical model and measurement functions needed to reproduce the tone bank."""
import csv
import numpy as np
from scipy import signal
from scipy.io import wavfile
from design_comb import WEB, modes
from design_tine_tone import DATA

RATE = 48000
HELD = 'E4'
Q_GRID = (.55, 1, 2, 4, 8, 16, 32)
RELEASE_MS = (0., .025, .05, .1, .2, .4, .8)
FIT_TIME = np.arange(round(.165*RATE))/RATE-.1
DB_PER_NEPER = 20/np.log(10)


def read(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def geometry(*, hold_out_e4=True):
    # The validation run excludes E4's fitted section. A production render
    # can use the full set of tuned contours, including E4.
    plan = {r['note']:(float(r['visible_length_mm']),float(r['mid_width_mm']))
            for r in read(DATA/'comb_photo/tine_photo_measurements.csv')}
    sections = {}
    for r in read(DATA/'tine_tone_design/sections.csv'):
        if not hold_out_e4 or r['note']!=HELD:
            sections.setdefault(r['note'],[]).append(float(r['thickness_mm']))
    if hold_out_e4:
        sections[HELD] = np.mean([sections[n] for n in ('D4','F4')],axis=0)
    result = {}
    for n,h in sections.items():
        hz,energy = modes(*plan[n],WEB,1,h[-1],ratios=np.array(h[:-2]),subdivisions=4,
                          pluck_offsets=[0])
        result[n] = (hz[:2],energy[0,:2]/energy[0,0])
    return result


def mechanical_velocity(time, hz, loss, release_ms):
    """Tip velocity per unit static modal deflection, with positive unit load."""
    omega = 2*np.pi*hz
    gamma = loss/DB_PER_NEPER
    wd = np.sqrt(omega**2-gamma**2)
    pole = complex(-gamma,wd)
    # Smooth 70 ms lift followed by a 20 ms hold. Convolve its load
    # increments with the exact velocity response to a unit force step.
    progress = np.clip((time+.09)/.07,0,1)
    lift = .5-.5*np.cos(np.pi*progress)
    jumps = np.diff(lift,prepend=0.)
    z = np.exp(pole/RATE)
    loading = signal.lfilter([1.], [1.,-z], jumps).imag
    # From slip onward the residual force is exp(-t/tau). The expression
    # is the analytic convolution of its derivative with the same response.
    t = np.maximum(time,0)
    tau = release_ms/1000
    if tau:
        release = (np.exp(pole*t)-np.exp(-t/tau))/(1+tau*pole)
    else:
        release = np.exp(pole*t)
    return omega**2/wd * (loading-np.where(time>=0,release.imag,0))


def pressure(velocity,hz,q):
    # An effective one-way resonant pickup per mode represents buildup between
    # tip motion and microphone pressure. Its gain at the carrier is unity.
    b,a = signal.iirpeak(hz,q,fs=RATE)
    return signal.lfilter(b,a,velocity)


def early_power(wave,time,hz):
    powers = []
    for start in (-.003,.005,.013):
        i = np.searchsorted(time,start-1e-10)
        y = wave[i:i+round(.024*RATE)]
        w = np.hanning(len(y))
        powers.append(abs(np.dot(y*w,np.exp(-2j*np.pi*hz*np.arange(len(y))/RATE))/w.sum())**2)
    return np.mean(powers)


def loss_rule(f,hz,loss,rule):
    if rule=='constant decay':
        return float(np.median(loss))
    if rule=='constant Q':
        return float(f*np.median(loss/hz))
    weights = np.exp(-.5*(np.log2(hz/f)/.5)**2)
    return float(np.exp(np.average(np.log(loss),weights=weights)))


def damping(training, field, freq_key):
    samples = [r for r in training if r[field] and int(r[field+'_n'])>=2]
    hz = np.array([float(r[freq_key]) for r in samples])
    loss = np.array([float(r[field]) for r in samples])
    scores = {}
    for rule in ('constant decay','constant Q','local decay'):
        errors = []
        for i,(f,v) in enumerate(zip(hz,loss)):
            keep = np.arange(len(loss))!=i
            errors.append(abs(np.log(loss_rule(f,hz[keep],loss[keep],rule)/v)))
        scores[rule] = float(np.median(errors))
    rule = min(scores,key=scores.get)
    return lambda f:loss_rule(f,hz,loss,rule), dict(rule=rule,loo_log_errors=scores,
                                                   training_notes=[r['note'] for r in samples])


def envelope(x, hz, seconds):
    n = max(5, round(seconds*RATE) | 1)
    win = signal.windows.hann(n)
    t = np.arange(len(x))/RATE
    return 2*abs(signal.fftconvolve(x*np.exp(-2j*np.pi*hz*t), win/win.sum(), mode='same'))


def crossing(env, threshold, start, end):
    hits = np.flatnonzero((env[start:end-1] < threshold) & (env[start+1:end] >= threshold))
    if not len(hits):
        return None
    i = start + hits[-1]
    return i+(threshold-env[i])/(env[i+1]-env[i])


def attack(x, freq, cycles):
    # x begins 100 ms before the estimated contact. Work with linear
    # pressure amplitude. Ascending thresholds are relative to the local rise.
    a = envelope(x, freq, cycles/freq)
    ms = RATE/1000
    floor = np.median(a[round(25*ms):round(65*ms)])
    noise = np.percentile(a[round(25*ms):round(65*ms)], 90) - floor
    region = a[round(93*ms):round(155*ms)]
    peak = np.percentile(region, 95)
    if peak < max(4*floor, floor+8*noise, 1e-6):
        return None
    lo, hi = floor + .1*(peak-floor), floor + .9*(peak-floor)
    above = np.flatnonzero(region >= hi)
    if not len(above):
        return None
    stop = round(93*ms)+above[0]+1
    high = crossing(a, hi, round(70*ms), stop+1)
    low = crossing(a, lo, round(70*ms), stop+1)
    if high is None or low is None or low>=high:
        return None
    return (high-low)/ms


def write_wav(path, audio, gain=1):
    wavfile.write(path, RATE, np.rint(np.clip(audio * gain, -1, 1) * 32767).astype('<i2'))
