"""Generate the listening room's disc data using the disc maker's geometry in inches.

Run from web/ in the public checkout.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

# Stable player clip IDs mapped to event files, independent of menu order.
SCORES = {
    'op10': {'op10-repeats':'restored', '2':'compact', '4':'opening', '6':'brisk'},
    'etudes': {'15':'2'},
    'chopin': {'prelude17-clear':'prelude17-clear',
               **dict(zip(map(str,range(21,40,2)), '17 13 7 15 23 6 21 86 1 11'.split()))},
    'second-phrases':{'61':'answer','62':'gentle','64':'espressivo','68':'even',
                      '69':'air','70':'written','79':'six','80':'four','81':'quiet'},
    'favorites2':{'60':'brull','71':'violin','72':'dvorak','76':'scriabin',
                  '77':'scriabin-a','82':'bort16','83':'bort36'},
    'visions': {f'vision{i}':str(i) for i in (1,5,6)},
}


def read(path):
    return json.loads(path.read_text())


def scores(project, geo, active):
    root = project/'arrangements/review'
    def events(folder, name):
        score = read(root/folder/(name+'.json'))
        assert score['revolution_seconds'] == geo['timing']['measured_revolution_seconds']
        return score['events']

    layouts = {key:events(folder, name) for folder, entries in SCORES.items() for key,name in entries.items() if key in active}
    for key, bar in zip(('54','56','58'), (27,35,69)):
        if key not in active:
            continue
        full = events('pavane-score', f'{bar}-box')
        layouts[key] = full
        layouts[f'pav{bar}'] = [e for e in full if e['voice']=='theme']

    for key,name in [('sampler','pachelbel_sampler'),('minimal_example','minimal_example')]:
        layouts[key] = read(project/'examples'/(name+'.json'))['events']
    layouts['sampler_3_turns'] = layouts['sampler']
    for key, ev in layouts.items():
        yield key, ev, geo['timing']['measured_revolution_seconds']
    # A listening trial can specify a different motor speed. The same turn
    # must drive geometry, rendering and the browser's rotation.
    for name in read(root/'rhythm/index.json'):
        score = read(root/'rhythm'/(name+'.json'))
        yield 'rhythm-'+name, score['events'], score['revolution_seconds']


def encode(events, geo, turn=None):
    from symphonium_disc_maker.arrangement import normalize_arrangement
    from symphonium_disc_maker.geometry import music_hole_angle, track_radius, note_to_track
    from symphonium_disc_maker.svg import build_svg
    source = {'events': events}
    if turn is not None:
        source['revolution_seconds'] = turn
    score = normalize_arrangement(source, geo)
    turn = score['revolution_seconds']
    nominal = geo['note_system']['note_hole_diameter']
    holes = []
    for e in score['events']:
        t,track = e['time_seconds'],e['track']
        assert note_to_track(geo,e['note'])==track
        radius = track_radius(geo,track)
        a = music_hole_angle(geo,e,turn,230)
        holes.append([t, track, round(radius*math.cos(a),8), round(-radius*math.sin(a),8), e.get('diameter',nominal)])

    from symphonium_disc_maker.preflight import music_review
    review = music_review(score, geo)
    assert not review['path_hits'], review['path_hits']
    # Independently compare every unmerged center against the cut layer, including the SVG y flip.
    svg = ET.fromstring(build_svg(score,geo,include_track_guides=False,include_note_labels=False))
    cx = float(svg.attrib['viewBox'].split()[2])/2
    centers = svg.findall('.//{*}circle')[2:]
    unmerged = [h for i,h in enumerate(holes) if i not in review['arcs']]
    assert len(centers)==len(unmerged)
    assert len(svg.findall('.//{*}path')) == sum(map(len,review['arcs'].values()))
    for node, (_,_,x,y,d) in zip(centers,unmerged):
        assert abs(float(node.get('r'))-d/2)<.000051
        assert abs(float(node.get('cx'))-cx-x)<.000051
        assert abs(float(node.get('cy'))-cx-y)<.000051

    contacts = [c for c in review['contacts'] if c['same_wheel']]
    reset = review['reset']
    if reset:
        reset = dict(mm=round(reset['shortest_arc']['arc_mm'], 3),
                     ms=round(reset['shortest_time']['solid_ms'], 1),
                     tighter=reset['below_factory'])
    return dict(holes=holes, gap=round(review['minimum_in']*25.4,4),
                collisions=[c['indices'] for c in contacts],
                joined=len(review['contacts'])-len(contacts), reset=reset)


def check_cut_files(project, layouts):
    for key,name in [('op10-repeats','review/op10/test-disc/chopin-mm.dxf')]:
        if key not in layouts:
            continue
        path = project/'arrangements'/name
        circles = []
        for record in path.read_text().split('0\nCIRCLE\n')[1:]:
            fields = record.splitlines()
            assert fields[:2] == ['8','CUT']
            circles.append(tuple(float(fields[i]) for i in (3,5,9)))
        cuts = circles[2:]
        assert len(cuts) == len(layouts[key]['holes'])
        for t,track,x,y,d in layouts[key]['holes']:
            expected = (25.4*x, -25.4*y, 12.7*d)
            closest = min(cuts,key=lambda cut:math.dist(cut,expected))
            assert math.dist(closest,expected)<.000002, (key,t,track,closest,expected)
            cuts.remove(closest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=Path('..'))
    args = parser.parse_args()
    destination = Path('public')
    sys.path.insert(0,str(args.project/'src'))
    sys.path.insert(0, str(args.project/'scripts'))
    from build_listening import ETUDE_SCORES
    SCORES['etudes'].update(ETUDE_SCORES)
    from symphonium_disc_maker.geometry import drive_hole_vertices, track_radius
    geo = read(args.project/'geometry.json')
    ns = geo['note_system']
    data = dict(turn=geo['timing']['measured_revolution_seconds'],start=230,
                travel=geo["timing"]["release"]["effective_travel_mm"]/25.4,
                diameter=geo['disc']['diameter'], center=geo['disc']['center_hole_diameter'],
                tracks=[track_radius(geo,i+1) for i in range(ns['track_count'])],
                names=ns['notes_inner_to_outer'],nominal=ns['note_hole_diameter'],
                drive=[[[round(x,8),round(-y,8)] for x,y in drive_hole_vertices(geo,i)]
                       for i in range(geo['drive_ring']['hole_count'])])
    catalog = (destination/'catalog.js').read_text()
    pieces = json.JSONDecoder().raw_decode(catalog.split('const pieces = ')[1])[0]
    durations = json.loads(catalog.split('const durations = ')[1])
    for piece in pieces:
        default = piece['tracks'][0]['k']
        assert durations[default] == data['turn'], default
    active = {t['k'] for p in pieces for t in p['tracks']}
    layouts = {}
    for key, ev, turn in scores(args.project,geo,active):
        if key not in active:
            continue
        assert abs(durations[key]-turn*(3 if key=='sampler_3_turns' else 1))<.00001, key
        layouts[key] = encode(ev,geo,turn)
        if turn != data['turn']:
            layouts[key]['turn'] = turn
        if key == 'op10-repeats':
            layouts[key]['cues'] = [[e['source_bar'], e['note'], e['time_seconds']]
                                    for e in ev if e.get('strike') == 1]
            assert len(layouts[key]['cues']) == 5
    if 'all_20_tines' in active:
        # Same ascending test as render_physical_discs.py, including the decay
        # after the 20th pluck. Never trigger the first tine again during decay.
        scale = [dict(time_seconds=round(.1+1.4*i, 6),track=i+1) for i in range(ns['track_count'])]
        assert scale[-1]['time_seconds'] < data['turn'] < durations['all_20_tines']
        layouts['all_20_tines'] = dict(encode(scale,geo), stop=data['turn'])
    references = {t['k'] for p in pieces for t in p['tracks'] if t['kind'] in ('Handpan','Piano')}
    assert active - layouts.keys() == references, active - layouts.keys()
    check_cut_files(args.project, layouts)
    data['layouts'] = layouts
    (destination/'discs.js').write_text('const discs = '+json.dumps(data,separators=(',',':'),allow_nan=False)+'\n')
    print('Layouts:',len(layouts),'Holes:',sum(len(d['holes']) for d in layouts.values()))
    print('Unmapped:',sorted(active-layouts.keys()))
    print('Overlaps:',{k:len(d['collisions']) for k,d in layouts.items() if d['collisions']})


if __name__=='__main__':
    main()
