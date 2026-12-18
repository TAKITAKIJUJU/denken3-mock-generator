"""Circuit topology of the *placed* Schemdraw elements, independent of labels."""
from collections import Counter, defaultdict

import pytest

from denken3.engine_foundation import full_family_svg as renderer


def _nets(monkeypatch, kind):
    placed = []
    add = renderer.Drawing.add

    def record(drawing, element):
        result = add(drawing, element)
        anchors = result.absanchors
        if 'start' in anchors and 'end' in anchors:
            points = tuple(tuple(round(c, 7) for c in anchors[key]) for key in ('start', 'end'))
            placed.append((type(result).__name__, *points))
        return result

    monkeypatch.setattr(renderer.Drawing, 'add', record)
    # Bypass the memoized public wrapper: a previous render might already be cached.
    renderer.sketch.__wrapped__(kind)
    nodes = {p for _, a, b in placed for p in (a, b)}
    parent = {p: p for p in nodes}

    def net(p):
        while p != parent[p]:
            p = parent[p]
        return p

    for name, a, b in placed:
        if name != 'Line':
            continue
        # A branch may terminate partway along another continuous wire.
        for p in nodes:
            ax, ay = a
            bx, by = b
            x, y = p
            if (abs((x-ax)*(by-ay)-(y-ay)*(bx-ax)) < 1e-6
                    and min(ax,bx) <= x <= max(ax,bx) and min(ay,by) <= y <= max(ay,by)):
                parent[net(p)] = net(a)
    parts = defaultdict(list)
    for name, a, b in placed:
        if name not in ('Line', 'Dot'):
            a, b = net(a), net(b)
            assert a != b, f'{kind}: {name} bypassed by a wire'
            parts[name].append((a,b))
    return parts


def test_maxwell_bridge_has_series_loss_parallel_reference_and_diagonal_detector(monkeypatch):
    parts = _nets(monkeypatch, 'ac_bridge_inductance')
    assert {k:len(v) for k,v in parts.items()} == {
        'SourceSin':1, 'Source':1, 'ResistorIEC':4, 'Inductor2':1, 'Capacitor':1,
    }
    supply = set(parts['SourceSin'][0])
    detector = set(parts['Source'][0])
    assert supply.isdisjoint(detector)
    cap = set(parts['Capacitor'][0])
    bottom, = cap & supply
    right, = cap & detector
    top, = supply - {bottom}
    left, = detector - {right}
    coil = set(parts['Inductor2'][0])
    assert left in coil
    midpoint, = coil - {left}
    assert midpoint not in supply | detector
    resistors = {frozenset(e) for e in parts['ResistorIEC']}
    assert resistors == {frozenset(p) for p in ((top,midpoint),(top,right),(bottom,left),(bottom,right))}


@pytest.mark.parametrize('kind,junction_degrees', [
    ('delta_rl_active_power', [2,2,2]),
    ('star_apparent_power', [1,1,1,3]),
])
def test_three_phase_contains_three_series_rl_branches(monkeypatch, kind, junction_degrees):
    parts = _nets(monkeypatch, kind)
    assert set(parts) == {'ResistorIEC','Inductor2'}
    assert len(parts['ResistorIEC']) == len(parts['Inductor2']) == 3
    junctions = Counter()
    for (a,mid1),(mid2,b) in zip(parts['ResistorIEC'],parts['Inductor2']):
        assert mid1 == mid2 and a != b
        junctions.update((a,b))
    assert sorted(junctions.values()) == junction_degrees
    assert len({b for _,b in parts['ResistorIEC']} - junctions.keys()) == 3


def test_resistance_voltmeter_spans_the_entire_ammeter_and_load(monkeypatch):
    parts = _nets(monkeypatch, 'ammeter_true_res')
    v, = parts['MeterV']; a, = parts['MeterA']; r, = parts['ResistorIEC']
    assert len(set(a) & set(r)) == 1
    assert set(v) == set(a) ^ set(r)
