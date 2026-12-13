"""Render individual tines and complete arrangements from the pluck simulation."""
import argparse
import json
from pathlib import Path

import numpy as np

from design_tine_tone import DATA, write_csv
from tine_model import (RATE, FIT_TIME, Q_GRID, attack, damping, early_power, geometry,
                        mechanical_velocity, pressure, read, write_wav)
from symphonium_disc_maker.arrangement import load_arrangement, normalize_arrangement
from symphonium_disc_maker.geometry import load_geometry

LEAD = round(.1*RATE)  # released at the score time after a modeled lift


def fit_pickup(velocity, hz, cycles, target_ms, fallback):
    if not target_ms:
        return fallback
    errors = []
    for q in Q_GRID:
        rise = attack(pressure(velocity,hz,q),hz,cycles)
        errors.append(abs(np.log(rise/float(target_ms))) if rise else np.inf)
    return Q_GRID[np.argmin(errors)] if np.isfinite(min(errors)) else fallback


def make_bank(notes, measured_fundamentals=None):
    shapes = geometry(hold_out_e4=False)
    rows = {r['note']:r for r in read(DATA/'tine_acoustics/tines.csv')}
    donors = [r for r in rows.values() if r['contexts']=='spaced' and r['bright_db']]
    laws = [damping(donors,rate,hz)[0] for rate,hz in
            [('loss_db_s','f0_hz'),('bright_loss_db_s','bright_hz')]]
    fit = json.loads((DATA/'pluck_simulation/calibration.json').read_text())['fit']
    treble_db = np.mean([float(rows[n]['bright_db']) for n in ('D6','E6')])
    bank, settings = [], []
    for note in notes:
        hz, compliance = shapes[note]
        # A later recording can supply a fundamental without a measured upper mode.
        if measured_fundamentals and note in measured_fundamentals:
            hz = list(hz)
            hz[0] = measured_fundamentals[note]
        row = rows[note]
        # The whole-disc playback is calibrated to the instrument. The
        # independent E4 experiment keeps its own withheld-note settings.
        losses = [float(row['loss_db_s'] or row['late_loss_db_s'] or laws[0](hz[0])),
                  float(row['bright_loss_db_s'] or laws[1](hz[1]))]
        length = LEAD + round(RATE*(60/losses[0]+.15))
        time = (np.arange(length)-LEAD)/RATE
        bands, pickup = [], []
        for mode,(f,loss,c) in enumerate(zip(hz,losses,compliance)):
            velocity = mechanical_velocity(time,f,loss,fit['release_ms'])*c
            key = ('rise_ms','bright_rise_ms')[mode]
            default = (fit['low_pickup_q'],fit['upper_pickup_q'])[mode]
            q = fit_pickup(velocity[:len(FIT_TIME)],f,(5,10)[mode],row[key],default)
            pickup.append(q)
            bands.append(pressure(velocity,f,q))
        ratio = early_power(bands[1],time,hz[1])/early_power(bands[0],time,hz[0])
        target_db = float(row['bright_db'] or treble_db)
        gain = 10**(target_db/20)/np.sqrt(ratio)
        wave = bands[0]+gain*bands[1]
        wave[-round(.1*RATE):] *= np.linspace(1.,0.,round(.1*RATE))
        bank.append(wave)
        settings.append(dict(note=note,fundamental_hz=round(hz[0],3),bright_hz=round(hz[1],3),
                             low_loss_db_s=round(losses[0],2),upper_loss_db_s=round(losses[1],2),
                             low_pickup_q=pickup[0],upper_pickup_q=pickup[1],early_bright_db=round(target_db,2),
                             upper_gain_db=round(20*np.log10(gain),2),samples=len(wave)))
    return bank,settings


def mix_score(events,count,bank,loop=False):
    mix = np.zeros(count)
    for track,wave in enumerate(bank,1):
        times = sorted(round(e['time_seconds']*RATE) for e in events if e['track']==track)
        for i,release in enumerate(times):
            start = release-LEAD
            following = times[i+1] if i+1<len(times) else (times[0]+count if loop else None)
            part = wave
            if following is not None and following-round(.09*RATE)<start+len(wave):
                # A wheel taking hold of this tine suppresses its old motion
                # over the next lift. Other ringing tines are independent.
                end = max(0,following-round(.02*RATE)-start)
                part = wave[:end].copy()
                fade = min(len(part),round(.07*RATE))
                if fade:
                    part[-fade:] *= .5+.5*np.cos(np.linspace(0,np.pi,fade))
            if loop:
                np.add.at(mix,(start+np.arange(len(part)))%count,part)
            else:
                lo,hi = max(0,start),min(count,start+len(part))
                if hi>lo:
                    mix[lo:hi] += part[lo-start:hi-start]
    return mix


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=Path('audio/physical'))
    args = p.parse_args()
    geo = load_geometry('geometry.json')
    notes = geo['note_system']['notes_inner_to_outer']
    bank,settings = make_bank(notes, geo['note_system'].get('measured_fundamentals_hz'))
    mixes = {}
    for path in sorted(Path('examples').glob('*.json')):
        score = normalize_arrangement(load_arrangement(path),geo)
        mixes[path.stem] = mix_score(score['events'],round(score['revolution_seconds']*RATE),bank,loop=True)
        if 'source_interval_seconds' in score:
            start, end = score['source_interval_seconds']
            duration = end - start
            if not np.isfinite(duration) or duration <= 0:
                raise ValueError(f'{path}: source interval must have a positive finite duration')
            rest = score.get('end_gap_seconds', 0.0)
            if not 0 <= rest < score['revolution_seconds']:
                raise ValueError(f'{path}: end gap must fit within the revolution')
            playing_time = score['revolution_seconds'] - rest
            if any(e['time_seconds'] >= playing_time for e in score['events']):
                raise ValueError(f'{path}: note falls within the reserved end gap')
            scale = duration / playing_time
            events = [dict(e, time_seconds=e['time_seconds'] * scale) for e in score['events']]
            mixes[path.stem + '_source_tempo'] = mix_score(events, round((duration + rest) * RATE), bank)
    mixes['pachelbel_sampler_3_turns'] = np.tile(mixes['pachelbel_sampler'],3)
    sequence = [dict(track=i+1,time_seconds=.1+1.4*i) for i in range(len(notes))]
    mixes['all_20_tines'] = mix_score(sequence,round(1.4*(len(notes)-1)*RATE)+len(bank[-1]),bank)
    # Reference level measured on the original calibration render. Keep it
    # independent of the arrangements installed in this checkout.
    gain = 0.00010777227671816245
    if any(np.max(np.abs(x))*gain > 1 for x in [*bank,*mixes.values()]):
        raise ValueError('Mix exceeds the calibrated range')
    args.output.mkdir(parents=True,exist_ok=True)
    tines = args.output/'tines'
    tines.mkdir(exist_ok=True)
    for name,wave in zip(notes,bank):
        write_wav(tines/(name+'.wav'),wave,gain)
    for name,wave in mixes.items():
        write_wav(args.output/(name+'.wav'),wave,gain)
    write_csv(args.output/'model_settings.csv',settings)


if __name__=='__main__':
    main()
