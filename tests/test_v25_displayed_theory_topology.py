"""Read connections from learner-visible SVG geometry, not generator metadata or netlists."""
from itertools import chain
import re
from xml.etree import ElementTree as ET

from denken3.engine_foundation.full_family_svg import sketch

NS = {"s": "http://www.w3.org/2000/svg"}
POINT = re.compile(r"[ML]\s*(-?[\d.eE+-]+),\s*(-?[\d.eE+-]+)")


def net(kind):
    root = ET.fromstring(sketch(kind))
    data = []
    for path in root.findall("s:path", NS):
        d = path.attrib["d"]
        pts = [tuple(round(float(z), 2) for z in q) for q in POINT.findall(d)]
        if not pts:
            continue
        typ = ("wire" if len(pts) <= 3 and d.count("M") == 1 else
               "coil" if len(pts) > 35 else "res" if len(pts) > 6 else "meter")
        data.append((typ, pts[0], pts[-1]))
    labels = {"".join(t.itertext()): (float(t.attrib["x"]), float(t.attrib["y"]) + 10)
              for t in root.findall("s:text", NS)}
    # Group wires meeting any terminal, including interior T-junctions.
    terminals = set(chain.from_iterable((a, b) for _, a, b in data))
    parent = {k: k for k in terminals}

    def find(k):
        while k != parent[k]:
            k = parent[k]
        return k

    for typ, a, b in data:
        if typ != "wire":
            continue
        dx, dy = b[0] - a[0], b[1] - a[1]
        for x, y in terminals:
            if (abs((x-a[0])*dy-(y-a[1])*dx) < .1 and
                    min(a[0], b[0])-.01 <= x <= max(a[0], b[0])+.01 and
                    min(a[1], b[1])-.01 <= y <= max(a[1], b[1])+.01):
                parent[find((x, y))] = find(a)
    return data, labels, find


def components_by_visible_label(data, labels, typ, names):
    edges = [(a, b) for t, a, b in data if t == typ]
    result = {}
    for name in names:
        x, y = labels[name]
        result[name] = min(edges, key=lambda ab: sum(((ab[0][i]+ab[1][i])/2-q)**2
                                                     for i, q in enumerate((x, y))))
    assert len(set(result.values())) == len(names) == len(edges)
    return result


def test_bridge_resistance_topology_matches_displayed_arm_labels():
    for kind in ("bridge_input_res", "bridge_balance_rx"):
        data, labels, _ = net(kind)
        names = ("R1", "R2", "R3", "R4", "Rg") if kind == "bridge_input_res" else ("R1", "R2", "R3", "Rx")
        parts = components_by_visible_label(data, labels, "res", names)
        nodes = set(chain.from_iterable(parts.values()))
        top, bottom = min(nodes, key=lambda p:p[1]), max(nodes, key=lambda p:p[1])
        left, right = min(nodes, key=lambda p:p[0]), max(nodes, key=lambda p:p[0])
        assert set(parts["R1"]) == {top, left}
        if kind == "bridge_input_res":
            assert set(parts["R2"]) == {left, bottom}
            assert set(parts["R3"]) == {top, right}
            assert set(parts["R4"]) == {right, bottom}
            assert set(parts["Rg"]) == {left, right}
        else:
            assert set(parts["R2"]) == {top, right}
            assert set(parts["R3"]) == {left, bottom}
            assert set(parts["Rx"]) == {right, bottom}


def test_wattmeters_each_have_a_series_coil_and_a_line_to_common_potential_coil():
    data, labels, find = net("two_wattmeter_pf")
    coils = components_by_visible_label(data, labels, "coil", ("W1 I", "W2 I", "W1 U", "W2 U"))
    # Derive phase source/load nodes independently by their visible positions.
    nodes = set(chain.from_iterable((a, b) for _, a, b in data))
    xs = tuple(sorted({p[0] for p in nodes}))
    sources = sorted((p for p in nodes if p[0] == xs[0]), key=lambda p:p[1])
    loads = sorted((p for p in nodes if p[0] == xs[-1]), key=lambda p:p[1])
    assert len(sources) == len(loads) == 3
    a, b, c = map(find, sources)
    aa, bb, cc = map(find, loads)
    assert b == bb and len({a, b, c, aa, cc}) == 5
    assert {k: set(map(find,v)) for k,v in coils.items()} == {
        'W1 I': {c,cc}, 'W1 U': {cc,b}, 'W2 I': {a,aa}, 'W2 U': {aa,b}
    }


def test_voltmeter_is_parallel_to_rx_and_ammeter_measures_total_current():
    data, labels, find = net("voltmeter_true_res")
    devices = components_by_visible_label(data, labels, 'meter', ('A','V'))
    rx = components_by_visible_label(data, labels, 'res', ('Rx',))['Rx']
    aa, vv = (set(map(find, devices[k])) for k in ('A','V'))
    assert vv == set(map(find,rx)) and len(vv) == len(aa) == 2
    assert len(aa & vv) == 1 and len(aa | vv) == 3


def test_layered_capacitor_does_not_join_its_plates_with_drawn_wire():
    data, labels, find = net('cap_dielectric_voltage')
    nodes = set(chain.from_iterable((a, b) for _, a, b in data))
    assert '+' in labels and '−' in labels
    assert find(min(nodes,key=lambda p:p[1])) != find(max(nodes,key=lambda p:p[1]))


def test_blind_solver_requires_explicit_physical_assumptions():
    import pytest
    from denken3.engine_foundation.full_families import SPEC, _stem
    from denken3.engine_foundation.full_family_blind import _PAT, solve_visible
    for family, removal in (
        ('cap_series_parallel_v','各コンデンサは初め無充電で、'),
        ('magnetic_circuit_current','空隙を除く鉄心部の'),
        ('magnetic_circuit_current','鉄心と空隙の断面積は等しく、'),
        ('millman_node_voltage','正極同士・負極同士で'),
    ):
        stem = _stem(family, tuple(x[0] for x in SPEC[family][2]))
        assert removal in stem and sum(bool(pat.fullmatch(stem)) for _,_,pat in _PAT) == 1
        with pytest.raises(ValueError, match='missing or ambiguous physical premise'):
            solve_visible({'stem':stem.replace(removal,''), 'choices':[{} for _ in range(5)]})


def test_blind_rejects_impossible_magnetic_coupling_before_matching_choices():
    import pytest
    from denken3.engine_foundation.full_families import _stem
    from denken3.engine_foundation.full_family_blind import solve_visible
    with pytest.raises(ValueError, match='coupling coefficient above unity'):
        solve_visible({'stem':_stem('series_aiding_inductance',(4,16,101)), 'choices':[{}]*5})
