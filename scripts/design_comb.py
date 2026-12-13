"""Size a 20-tine stepped comb from the side silhouette and measured pitches."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np
from scipy.linalg import eigh
from scipy.optimize import brentq

YOUNG = 200_000.0  # N/mm², assumed steel
DENSITY = 7.85e-9  # tonne/mm³, consistent with N, mm and seconds
WEB = 16.5  # mm from ideal clamp to pad shoulder
SPACING = 2.9952  # mm between pluckers
# Side-profile crop pixel coordinates, from root toward pad. Local visible
# thickness is the distance between the upper and lower edges of the face.
X = np.array([1380, 1350, 1260, 1180, 1100, 1040, 980, 900, 820, 730, 680])
DEPTH = np.array([34, 30, 27, 23, 20, 18, 18, 27, 26, 25, 28])
STATIONS = np.r_[0., (1400-X)/(1400-625), 1.]
RATIO = np.r_[DEPTH[0], DEPTH, DEPTH[-1]]/92  # thick pad ≈ 92 px

def modes(length, width, web, scale, pad, subdivisions=2, ratios=RATIO, pluck_offsets=None):
    # Cubic Hermite elements terminate at every change of contour. Use
    # separate endpoint thicknesses at the pad shoulder to preserve its step.
    bounds = np.r_[web*STATIONS, length]
    profile = scale*ratios
    left = np.r_[profile[:-1], pad]
    right = np.r_[profile[1:], pad]
    count = np.maximum(1, np.ceil(np.diff(bounds)*subdivisions).astype(int))
    d = np.repeat(np.diff(bounds)/count, count)
    a = np.concatenate([np.linspace(lo, hi, n+1)[:-1] for lo, hi, n in zip(left,right,count)])
    b = np.concatenate([np.linspace(lo, hi, n+1)[1:] for lo, hi, n in zip(left,right,count)])
    # Five Gauss points integrate both the cubic stiffness field and the
    # consistent mass matrix exactly within a straight-tapered element.
    points, weights = np.polynomial.legendre.leggauss(5)
    stiffness = np.zeros((len(d),4,4))
    mass = np.zeros_like(stiffness)
    for s, weight in zip((points+1)/2, weights/2):
        h = a+(b-a)*s
        shape = np.array(np.broadcast_arrays(1-3*s*s+2*s**3, d*(s-2*s*s+s**3),
                                             3*s*s-2*s**3, d*(-s*s+s**3))).T
        bend = np.array([(-6+12*s)/d**2, (-4+6*s)/d, (6-12*s)/d**2, (-2+6*s)/d]).T
        stiffness += np.einsum('i,ij,ik->ijk', weight*d*YOUNG*width*h**3/12, bend, bend)
        mass += np.einsum('i,ij,ik->ijk', weight*d*DENSITY*width*h, shape, shape)
    size = 2*(len(d)+1)
    k, m = np.zeros((size,size)), np.zeros((size,size))
    for i, (ke,me) in enumerate(zip(stiffness,mass)):
        block = np.s_[2*i:2*i+4,2*i:2*i+4]
        k[block] += ke
        m[block] += me
    # Clamp translation and slope at the slot root. Largest eigenvalues of
    # M v = mu K v are the reciprocals of the lowest squared frequencies.
    if pluck_offsets is None:
        mu = eigh(m[2:,2:], k[2:,2:], eigvals_only=True, subset_by_index=[size-5,size-3])
        return 1/(2*np.pi*np.sqrt(mu[::-1]))
    mu, vectors = eigh(m[2:,2:], k[2:,2:], subset_by_index=[size-5,size-3])
    # These modes are K-normalized. For a slowly applied point force at x,
    # energy in mode j at release is proportional to its squared ordinate.
    vectors = np.pad(vectors[:,::-1], ((2,0),(0,0)))
    edges = np.r_[0., np.cumsum(d)]
    points = length - np.asarray(pluck_offsets)
    indices = np.clip(np.searchsorted(edges, points)-1, 0, len(d)-1)
    t = (points-edges[indices])/d[indices]
    shape = np.array([1-3*t*t+2*t**3,d[indices]*(t-2*t*t+t**3),
                      3*t*t-2*t**3,d[indices]*(-t*t+t**3)]).T
    local = vectors[2*indices[:,None]+np.arange(4)]
    energies = np.einsum('ij,ijk->ik',shape,local)**2
    return 1/(2*np.pi*np.sqrt(mu[::-1])), energies


def nominal(note):
    semitones = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)
    return 440*2**((12*(int(note[1])-4)+semitones[note[0]]-9)/12)


def fit(rows, tuning, additional=None):
    additional = (additional or {}) if tuning == "recorded" else {}
    lengths = [float(r['visible_length_mm']) for r in rows]
    widths = [float(r['mid_width_mm']) for r in rows]
    targets = [additional[r['note']] if r['note'] in additional else
               float(r['fundamental_hz']) if tuning=='recorded' and r['fundamental_hz']
               else nominal(r['note']) for r in rows]
    # Scaling every thickness equally scales all bending frequencies equally.
    pad = targets[0]/modes(lengths[0], widths[0], WEB, 1, 1)[0]
    results = []
    for r,L,w,target in zip(rows,lengths,widths,targets):
        scale = brentq(lambda s: modes(L,w,WEB,s,pad)[0]-target, .25, 6., xtol=1e-7)
        f = modes(L,w,WEB,scale,pad)
        check = modes(L,w,WEB,scale,pad,subdivisions=4)
        if np.max(abs(check/f-1)) > 1e-4:
            raise ValueError(f"Mesh refinement failed for {r['note']}")
        # Check the actual rounded dimensions delivered in the table.
        f = modes(L,w,WEB,round(scale,3),round(pad,3),subdivisions=4)
        bright = float(r['bright_hz']) if r['bright_hz'] else None
        mass_mg = DENSITY*1e9*w*(L-WEB)*pad  # total pad mass, tonne to mg
        results.append(dict(track=int(r['track']), note=r['note'], length_mm=L, width_mm=w,
                            web_mm=WEB, pad_length_mm=round(L-WEB,2), pad_thickness_mm=round(pad,3),
                            web_scale_mm=round(scale,3), min_web_mm=round(scale*RATIO.min(),3),
                            pad_mass_mg=round(mass_mg,1), target_hz=round(target,3),
                            target_source='factory MOVs' if r['note'] in additional else
                            'M4A' if tuning=='recorded' and r['fundamental_hz'] else 'equal temperament',
                            fundamental_hz=round(f[0],3), error_cents=round(1200*np.log2(f[0]/target),2),
                            mode2_hz=round(f[1],1), mode3_hz=round(f[2],1),
                            measured_bright_hz=bright, mode2_error_pct=round(100*(f[1]/bright-1),2) if bright else None))
    return results


def drawing(rows, output):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon, Rectangle

    # The drawing coordinate system is in physical mm. PDF export at 100%
    # preserves the length scale. At left, all free ends line up at y=0.
    fig = plt.figure(figsize=(176/25.4,108/25.4))
    ax = fig.add_axes([0,0,1,1], xlim=(0,176), ylim=(0,108), aspect='equal')
    ax.axis('off')
    ax.text(7,99,'Symphonium comb',size=15,weight='bold')
    ax.text(7,93,'Proposed steel sections  /  dimensions in millimetres',size=8)
    ax.text(7,83,'Top view',size=10,weight='bold')
    ax.text(89,83,'Side profiles',size=10,weight='bold')
    ax.text(89,78,'Fixed end at left, plucker at right',size=7)
    tip_y = 36
    for i,r in enumerate(rows):
        L,w,pad,scale = (r[k] for k in ('length_mm','width_mm','pad_thickness_mm','web_scale_mm'))
        x = 8+(19-i)*SPACING
        ax.add_patch(Rectangle((x-w/2,tip_y),w,L,fc='#8498a5',ec='#344852',lw=.35))
        ax.add_patch(Rectangle((x-w/2,tip_y),w,L-WEB,fc='#c78942',ec='none'))
        ax.add_patch(Rectangle((x-SPACING/2,tip_y+L),SPACING,72-(tip_y+L),fc='#344852',ec='none'))
        column, index = divmod(i,10)
        x, y = 87+column*44, 72-index*5.2
        ax.text(x-1,y-.9,r['note'],ha='right',size=6.5)
        xs = x+np.r_[0,WEB*STATIONS,WEB,L,L]
        thickness = r.get('web_depths_mm',scale*RATIO)
        ys = y-np.r_[0,thickness,pad,pad,0]
        ax.add_patch(Polygon(np.column_stack([xs,ys]),closed=True,fc='#8297a4',ec='#344852',lw=.35))
        ax.add_patch(Rectangle((x+WEB,y-pad),L-WEB,pad,fc='#c78942',ec='none'))
    ax.text(8,32,'A6',ha='center',size=7)
    ax.text(8+19*SPACING,32,'C4',ha='center',size=7)
    ax.text(7,24,'Gold shows the thicker free-end section.',size=7)
    ax.text(7,18,'The base is schematic. Tine lengths, widths and thicknesses are drawn at the same scale.',size=7)
    ax.plot([8,18],[10,10],c='#344852',lw=1.5)
    ax.text(20,9,'10 mm  /  print PDF at 100%',size=7)
    fig.savefig(output/'comb_drawing.pdf')
    fig.savefig(output/'comb_drawing.png',dpi=210)
    plt.close(fig)


def e4_overtone_variant(row, output):
    # Fit a second datum by making the middle relief shallower. Keep both
    # shoulder locations, the pad and the photographed plan dimensions fixed.
    length, width, pad = (row[k] for k in ('length_mm','width_mm','pad_thickness_mm'))
    linear = np.interp(STATIONS, [0,1], RATIO[[0,-1]])
    def tuned(fill):
        ratios = RATIO + fill*(linear-RATIO)
        def frequencies(scale):
            return modes(length,width,WEB,scale,pad,ratios=ratios)
        scale = brentq(lambda s: frequencies(s)[0]-row['target_hz'], .25, 6.)
        return ratios*scale, frequencies(scale)
    fill = brentq(lambda amount: tuned(amount)[1][1]-row['measured_bright_hz'], 0., 1.)
    thickness = np.round(tuned(fill)[0],3)
    freq = modes(length,width,WEB,1,pad,subdivisions=4,ratios=thickness)
    positions = np.r_[WEB*STATIONS, WEB, length]
    with (output/'e4_two_frequency_profile.csv').open('w',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow(['x_from_root_mm','thickness_mm'])
        writer.writerows(zip(np.round(positions,5), np.r_[thickness,pad,pad]))
    print('E4 with two fitted modes, Hz:', np.round(freq,2), 'relief fill:', round(fill,3))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tuning', choices=['recorded','equal'], default='recorded')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with Path('docs/data/comb_photo/tine_photo_measurements.csv').open() as f:
        rows = list(csv.DictReader(f))
    # Check the solver against the analytic uniform cantilever.
    beta = np.array([1.87510407,4.69409113,7.85475744])
    exact = beta**2/(2*np.pi*28**2)*np.sqrt(YOUNG*.7**2/(12*DENSITY))
    np.testing.assert_allclose(modes(28,2.5,WEB,.7,.7,ratios=np.ones_like(RATIO)),exact,rtol=1e-5)
    ns = json.loads(Path('geometry.json').read_text())['note_system']
    results = fit(rows,args.tuning,ns.get('measured_fundamentals_hz'))
    args.output.mkdir(parents=True,exist_ok=True)
    for name, data in [('tines',results), ('web_profile',[dict(x_from_root_mm=round(WEB*s,5),
                                 fraction_of_web_scale=round(r,8)) for s,r in zip(STATIONS,RATIO)])]:
        with (args.output/(name+'.csv')).open('w',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(data)
    drawing(results,args.output)
    e4_overtone_variant(next(r for r in results if r['note']=='E4'),args.output)


if __name__=='__main__':
    main()
