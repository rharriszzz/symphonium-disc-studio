"""Fit bass-photo-derived underside contours to the Symphonium's acoustic targets."""
import argparse
import csv
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares, brentq

from design_comb import RATIO, STATIONS, WEB, drawing, modes

DATA = Path('docs/data')
DEFAULT_OUTPUT = DATA/'tine_tone_design'
LINEAR = np.interp(STATIONS, [0, 1], RATIO[[0,-1]])


def thickness(scale, fill):
    return scale*(RATIO + fill*(LINEAR-RATIO))


def solve(row, fixed_fill=None):
    length, width, pad, pitch = (float(row[k]) for k in
                                 ('length_mm','width_mm','pad_thickness_mm','target_hz'))
    def frequencies(scale, fill):
        return modes(length,width,WEB,1,pad,ratios=thickness(scale,fill))[:2]
    if fixed_fill is None:
        targets = [pitch,float(row['measured_bright_hz'])]
        fit = least_squares(lambda p: np.log(frequencies(*p)/targets),
                            [float(row['web_scale_mm']),0.], bounds=([.25,-.4],[6.,.85]),
                            diff_step=1e-4, gtol=1e-10)
        scale, fill = fit.x
        if np.max(np.abs(fit.fun))>.0001:
            raise ValueError(f"Unmet modal target on {row['note']}")
    else:
        fill = fixed_fill
        scale = brentq(lambda s: frequencies(s,fill)[0]-pitch,.25,6)
    return thickness(scale,fill), float(fill)


def write_csv(path, rows):
    with path.open('w',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def design(output):
    with (DATA/'comb_design/tines.csv').open() as f:
        rows = list(csv.DictReader(f))
    with (DATA/'tine_acoustics/tines.csv').open() as f:
        recordings = {r['note']:r for r in csv.DictReader(f)}
    profiles, summary, drawings, fills = [], [], [], []
    for row in rows:
        note = row['note']
        ac = recordings[note]
        # For the last three tines only, transfer a common shape adjustment
        # from the adjacent D6 and E6 tines with identified upper lines.
        fallback = None if ac['bright_hz'] else np.mean(fills[-2:])
        depth, fill = solve(row, fallback)
        if fallback is None:
            fills.append(fill)
        depth = np.round(depth,3)
        length,width,pad,pitch = [float(row[k]) for k in ('length_mm','width_mm','pad_thickness_mm','target_hz')]
        freq, energy = modes(length,width,WEB,1,pad,ratios=depth,subdivisions=4,pluck_offsets=[0,.5,1])
        coarse = modes(length,width,WEB,1,pad,ratios=depth,subdivisions=2)
        np.testing.assert_allclose(freq,coarse,rtol=1e-4)
        ratio_db = 10*np.log10(energy[:,1]/energy[:,0])
        evidence = 'spaced, multiple holes'
        if fallback is not None:
            evidence = 'upper frequency inferred'
        elif ac['contexts']=='crowded':
            evidence = 'overlapping attacks'
        elif int(ac['sampled_hole_positions'])==1:
            evidence = 'one spaced hole repeated'
        positions = np.r_[WEB*STATIONS,WEB,length]
        for x,h in zip(positions,np.r_[depth,pad,pad]):
            profiles.append(dict(note=note,x_from_clamp_mm=round(x,5),thickness_mm=h))
        drawings.append(dict(note=note,length_mm=length,width_mm=width,pad_thickness_mm=pad,
                             web_scale_mm=1.,web_depths_mm=depth))
        summary.append(dict(note=note,length_mm=length,width_mm=width,pad_length_mm=round(length-WEB,2),
                            pad_thickness_mm=pad,min_web_mm=min(depth),relief_fill=round(fill,5),
                            pitch_target_hz=pitch,pitch_source=row['target_source'],
                            upper_target_hz=ac['bright_hz'],upper_evidence=evidence,
                            f1_hz=round(freq[0],3),f2_hz=round(freq[1],2),f3_hz=round(freq[2],1),
                            pitch_error_cent=round(1200*np.log2(freq[0]/pitch),3),
                            upper_error_cent=round(1200*np.log2(freq[1]/float(ac['bright_hz'])),3) if ac['bright_hz'] else '',
                            pluck_energy2_over_1_tip_db=round(ratio_db[0],2),
                            pluck_energy2_over_1_half_mm_in_db=round(ratio_db[1],2),
                            pluck_energy2_over_1_one_mm_in_db=round(ratio_db[2],2),
                            observed_bright_attack_db=ac['bright_db']))
    # Hide each interior upper-frequency target and interpolate the contour
    # adjustment of its immediate neighbors. Refit only the known pitch.
    for i,r in enumerate(summary):
        r['neighbor_only_upper_error_pct'] = ''
        if 0<i<len(fills)-1:
            h,_ = solve(rows[i],.5*(fills[i-1]+fills[i+1]))
            predicted = modes(r['length_mm'],r['width_mm'],WEB,1,r['pad_thickness_mm'],ratios=h)[1]
            r['neighbor_only_upper_error_pct'] = round(100*(predicted/float(r['upper_target_hz'])-1),2)
    output.mkdir(exist_ok=True,parents=True)
    write_csv(output/'sections.csv',profiles)
    write_csv(output/'tones.csv',summary)
    drawing(drawings,output)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    design(p.parse_args().output)
