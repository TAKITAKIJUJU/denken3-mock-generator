"""Private, read-only C authoring leads. Not a source of parameterSpec or approval.

Only the named projection is read. AI prose supplies review cues, NEVER numbers,
equations, code, or constraints for execution. Offsets refer to the NFKC string.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import re
import time
from unicodedata import normalize

from . import c_source
from .catalog.adapt import AUTHORING_FIELDS
from .models import canonical, digest


_CUES = {
    "resistance": r"抵抗|Ω|R[1-3]\b", "potential": r"電圧|電位|電源|[0-9]V",
    "current": r"電流", "polarity": r"極性|符号|向き", "node": r"ミルマン|節点|キルヒホッフ",
    "positive": r">\s*0(?!\.)|正の", "loss": r"損失|水頭", "power": r"電力|出力|入力",
    "power-factor": r"力率|cos[φθ]", "power-ratio": r"電力比|[PW]1/[PW]2|[PW]2/[PW]1",
    "balance": r"平衡|収支", "constant": r"一定|不変|変化しない", "ceiling": r"(?:<=|≦|≤)\s*1",
    "flow": r"流量|水量|揚水量|Q[PG]|蒸気量|蒸気流量", "head": r"(?<!熱)落差|揚程", "heat-drop": r"熱落差",
    "efficiency": r"効率|η", "duration": r"時間|TG", "enthalpy": r"エンタルピー|h1|h2",
    "reciprocal": r"逆数|割らず|逆に|取り違え", "square": r"2乗|二乗", "square-root": r"平方根",
    "omission": r"忘れ|見落|無視", "conversion": r"換算|変換", "inversion": r"逆算|逆問",
    "topology": r"並列|直列|短絡|開放|同型|類題|同系統|同一公式|接続",
}
_UNCERTAIN = r"不明|未確認|不確|判読|曖昧|推測|推定|かもしれ|おそらく|[?□�]"
_NEGATION = r"ない|なく|否定|不可|禁止|不可能|誤り|該当せず|除外|できず|ではな|[≠]"
_KINDS = ("skill", "check-method", "precondition", "editable", "limit", "misconception",
          "alternative", "inverse", "wire-review", "similarity")
_FAMILIES = {
    "theory:直流回路": ("dc", r"直流|抵抗|電流|電圧", "node-balance"),
    "power:水力発電": ("hydro", r"揚水", "cycle-energy"),
    "power:送電": ("line", r"線路損失", "line-loss"),
    "power:配電": ("line", r"線路損失", "line-loss"),
    "power:汽力発電": ("steam-turbine", r"タービン", "enthalpy-balance"),
}


def _leaves(obj, depth=0):
    if depth > 3:
        raise ValueError("depth")
    if type(obj) is str and len(obj) <= 4096:
        yield normalize("NFKC", obj)
    elif type(obj) in (list, dict) and len(obj) <= 40:
        # Never disclose arbitrary AI dictionary keys.
        for child in obj.values() if isinstance(obj, dict) else obj:
            yield from _leaves(child, depth + 1)
    else:
        raise ValueError("unsafe-shape")


def analyze(hints):
    """Field-aware leads; uncertainty and negative contexts are kept out of proposals."""
    result = {}
    for field, kind in zip(AUTHORING_FIELDS, _KINDS, strict=True):
        obj = hints.get(field) if type(hints) is dict else None
        try:
            texts = [] if obj is None else list(_leaves(obj))
            if sum(map(len, texts)) > 8192:
                raise ValueError("size")
        except ValueError:
            result[field] = dict(kind=kind, state="ambiguous", cues=[])
            continue
        signs = defaultdict(set)
        for text in texts:
            for clause in re.split(r"[。;\n]", text):
                sign = ("uncertain" if re.search(_UNCERTAIN, clause) else
                        "negative" if re.search(_NEGATION, clause) else "mention")
                for tag, pattern in _CUES.items():
                    if re.search(pattern, clause):
                        signs[tag].add(sign)
        cues = [{"category": k, "context": sorted(signs[k])} for k in sorted(signs)]
        if not any(t.strip() for t in texts):
            state = "missing"
        elif any({"mention", "negative"} <= s for s in signs.values()) or any("矛盾" in t for t in texts):
            state = "conflict"
        elif any(re.search(_UNCERTAIN, t) for t in texts):
            state = "uncertain"
        elif any(re.search(_NEGATION, t) for t in texts):
            state = "negation-review"
        else:
            state = "unverified" if signs else "unresolved"
        result[field] = dict(kind=kind, state=state, cues=cues)
    return result


# Strict label + unit grammars. No generic "nearest number" match. The denominator
# of a ratio and the direction of an efficiency conversion are part of the label.
_NUM = r"([0-9]{1,7}(?:\.[0-9]{1,6})?)"
_STEAM = [
    ("generator_mw", "MW", r"発電機出力(?:が|は)?", r"MW"),
    ("shaft_mw", "MW", r"タービン出力(?:が|は)?", r"MW"),
    ("generator_pct", "%", r"発電機の?効率(?:が|は)?", "%"),
    ("turbine_pct", "%", r"タービンの?効率(?:が|は)?", "%"),
    ("inlet_kjkg", "kJ/kg", r"タービン入口(?:における蒸気の)?比?エンタルピー(?:が|は)?", "kJ/kg"),
    ("outlet_kjkg", "kJ/kg", r"(?:復水器入口|タービン出口)(?:における蒸気の)?比?エンタルピー(?:が|は)?", "kJ/kg"),
    ("flow_th", "t/h", r"使用蒸気量(?:が|は)?", "t/h"),
]
_HYDRO = [
    ("gross_m", "m", r"総落差(?:\s*:\s*H0\s*=|は)?", r"m(?![0-9/])"),
    ("loss_percent", "%", r"損失水頭(?:は揚水・発電共に総落差の|:\s*h[GP]\s*=\s*H0\s*の)", "%"),
    ("flow_m3s", "m3/s", r"共に流量は", "m3/s"),
    ("gen_m3s", "m3/s", r"発電使用水量:\s*QG\s*=", "m3/s"),
    ("pump_m3s", "m3/s", r"揚水量:\s*QP\s*=", "m3/s"),
    ("gen_combined_pct", "%", r"発電運転時の効率:[^\n=]{1,60}=", "%"),
    ("pump_combined_pct", "%", r"ポンプ運転時の効率:[^\n=]{1,60}=", "%"),
    ("gen_hours", "h", r"発電運転時間:\s*TG\s*=", "h"),
    ("pump_pct turbine_pct", "%", r"ポンプ効率・水車効率共に", "%"),
    ("generator_pct motor_pct", "%", r"発電効率・電動機効率共に", "%"),
]
_DC = {
    "left_v": (r"左側直流電(?:圧源|源)(?:\(上正極\))?", "V"),
    "right_v": (r"右側直流電(?:圧源|源)(?:\([上下]正極\))?", "V"),
    "left_ohm": ("左上抵抗", "Ω"), "right_ohm": ("右上抵抗", "Ω"),
    "center_ohm": ("中央縦抵抗", "Ω"),
}


def _dc(conditions, diagrams, stem, add, flags):
    roles = {}
    for i, c in enumerate(conditions):
        for name, (label, unit) in _DC.items():
            meaning = normalize("NFKC", c.get("meaning") or "")
            if not re.fullmatch(label, meaning):
                continue
            if c.get("unit") != unit:
                flags.add("unit-mismatch")
                continue
            if name in roles:
                flags.add("ambiguous-components")
            roles[name] = c
            add(name, c.get("value"), unit, f"conditions[{i}]")
            if name == "right_v" and "正極" in meaning:
                add("right_positive_top", "上正極" in meaning, "polarity", f"conditions[{i}].meaning")
    if "端子間電圧" in stem:
        add("target", "voltage", "quantity", "stem:terminal-voltage")
    if "電流" in stem and "電流を図" in stem:
        add("target", "current", "quantity", "stem:branch-current")
        flags.add("review-current-reference")
    if len(diagrams) != 1:
        flags.add("missing-or-ambiguous-figure")
        return
    if set(roles) != set(_DC):
        flags.add("unresolved-topology")
        return
    figure = diagrams[0]["evidence"]
    parts = figure["components"] + figure["sources"]
    by_symbol = {p["symbol"]: p for p in parts}
    if (figure.get("switches") or len(parts) != 5 or len(by_symbol) != 5
            or set(by_symbol) != {r["symbol"] for r in roles.values()}):
        flags.add("unresolved-topology")
        return
    nodes = {}
    for name, c in roles.items():
        p = by_symbol[c["symbol"]]
        if (p.get("type") != ("resistor" if name.endswith("_ohm") else "dc_voltage_source")
                or c["value"] != p["value"] or c["unit"] != p["unit"]):
            flags.add("figure-mismatch")
        nodes[name] = set(p["connected_nodes"])
    # Node names are not role identifiers; locate junction and return by incidence.
    junction, = nodes["center_ohm"] & nodes["right_ohm"] & nodes["left_ohm"]
    common, = nodes["center_ohm"] & nodes["right_v"] & nodes["left_v"]
    if junction == common or len(set.union(*nodes.values())) != 4 or any(len(n) != 2 for n in nodes.values()):
        flags.add("unresolved-topology")
        return
    for side in ("left", "right"):
        source = side + "_v"
        terminal, = nodes[source] & nodes[side + "_ohm"]
        polarity = by_symbol[roles[source]["symbol"]]["polarity_reference"]
        if polarity == f"{terminal}(+) / {common}(-)":
            positive = True
        elif polarity == f"{common}(+) / {terminal}(-)":
            positive = False
        else:
            flags.add("unknown-polarity")
            continue
        if side == "right":
            add("right_positive_top", positive, "polarity", "circuits[0].evidence.sources:incidence")
        elif not positive:
            flags.add("unsupported-polarity")


def _line(stem, add, flags):
    for name, cue in {"three-wire": "三相3線", "loss": r"線路損失は変わらなかった",
                      "voltage": r"端子電圧は変わらない"}.items():
        if not re.search(cue, stem):
            flags.add("check-" + name)
    # A % is not a fraction. Bind unindexed factors to their explicit W subscripts.
    for match in re.finditer(r"力率\s*" + _NUM + r"\s*%\s*[,、]\s*W_?([12])\b", stem):
        add("pf" + match[2] + "_pct", float(match[1]), "%", f"stem:{match.start(1)}")
    for match in re.finditer(r"力率\s*cosφ([12])\s*=\s*" + _NUM + r"(?=\s*\(遅れ\))", stem):
        add("pf" + match[1] + "_pct", float(Decimal(match[2])*100), "%", f"stem:{match.start(2)}:ratio-to-pct")
    for match in re.finditer(r"P_?1がP_?2の" + _NUM + "倍", stem):
        add("p1_over_p2", float(match[1]), "ratio", f"stem:{match.start(1)}")


def _wanted(family, stem):
    if family == "dc":
        return set(_DC) | {"right_positive_top", "target"}
    if family == "line":
        return {"pf1_pct", "p1_over_p2" if "倍であった" in stem else "pf2_pct"}
    if family == "hydro":
        return {"gross_m", "loss_percent"} | (
            {"gen_m3s", "pump_m3s", "gen_combined_pct", "pump_combined_pct", "gen_hours"}
            if "発電運転時間" in stem else {"flow_m3s", "pump_pct", "turbine_pct", "generator_pct", "motor_pct"})
    if family == "steam-turbine":
        return {"inlet_kjkg", "outlet_kjkg"} | (
            {"generator_mw", "generator_pct", "flow_th"} if "発電機出力" in stem
            else {"shaft_mw", "turbine_pct"})
    return set()


def propose(topic, section, stem, conditions, diagrams, hints):
    """Extract review candidates, never an executable plan; no access to answer/solution."""
    leads = analyze(hints)
    flags, values = set(), defaultdict(list)
    row = dict(delivery="HOLD", family=None, analysis=leads, offers={}, notes=[],
               missing=[], ambiguous=[], state="unsupported")
    if not isinstance(stem, str) or not stem.strip() or len(stem) > 4096:
        return {**row, "state": "missing", "notes": ["stem"]}
    stem = normalize("NFKC", stem)
    if topic not in _FAMILIES or section != "A":
        return row
    family, marker, check = _FAMILIES[topic]
    if not re.search(marker, stem) or (family == "line" and "力率" not in stem):
        return row
    row.update(family=family, suggestedCheck=check)
    if re.search(r"[�□?]|判読不能|OCR欠損", stem):
        flags.add("ocr-review")
    if re.search(r"(?:ではない|でない|未確定|不明|矛盾|と異なる)", stem):
        flags.add("negation-or-conflict")
    if re.search("図|表[にの]", stem) and not diagrams:
        flags.add("check-missing-figure")
    if any(x["state"] in ("conflict", "uncertain") for x in leads.values()):
        flags.add("review-analysis")

    def add(name, val, unit, pointer):
        if unit == "polarity":
            valid = type(val) is bool
        elif unit == "quantity":
            valid = val in ("current", "voltage")
        else:
            valid = type(val) in (int, float) and 0 < val <= (100 if unit == "%" else 1e7)
            if valid and int(val) == val:
                val = int(val)
        if not valid:
            flags.add("invalid-value")
            return
        values[name].append(dict(unit=unit, value=val, source=pointer))

    try:
        if family == "dc":
            _dc(conditions, diagrams, stem, add, flags)
        elif family == "line":
            _line(stem, add, flags)
        else:
            for keys, unit, label, suffix in (_HYDRO if family == "hydro" else _STEAM):
                for match in re.finditer(label + r"\s*" + _NUM + r"\s*" + suffix + r"(?![A-Za-z0-9/])", stem):
                    for name in keys.split():
                        add(name, float(match[1]), unit, f"stem:{match.start(1)}")
            if family == "steam-turbine" and any(v["value"] > 5000 for k, vals in values.items()
                                                   if k.endswith("_kjkg") for v in vals):
                # A trigger for checking the printed scale, not a replacement value.
                flags.add("review-enthalpy-scale")
    except (KeyError, ValueError, TypeError, AttributeError, IndexError):
        flags.add("missing-or-malformed-structure")
    if family == "hydro":
        row["sought"] = [key for key, label in (("generation", "発電機?出力|発電出力"),
                          ("pump", "電動機入力|揚水入力"), ("duration", "揚水所要時間"),
                          ("efficiency", "揚水総合効率")) if re.search(label, stem)]
    elif family == "line":
        row["sought"] = (["power-ratio"] if re.search(r"W_?2\s*は\s*W_?1\s*の何倍", stem)
                         else ["power-factor"] if re.search(r"力率cosφ2.{0,6}の値", stem) else [])
    elif family == "steam-turbine":
        row["sought"] = [key for key, label in (("turbine-efficiency", "タービン効率の値"),
                          ("steam-flow", "蒸気量の値")) if label in stem]
    else:
        row["sought"] = [v["value"] for v in values.get("target", [])]
    if not row["sought"]:
        flags.add("unknown-target")
    ambiguous = [name for name, vals in values.items()
                 if len({v["value"] for v in vals}) > 1]
    if ambiguous:
        flags.add("multiple-values")
    nums = [v[0]["value"] for v in values.values() if type(v[0]["value"]) in (int, float)]
    if len(set(nums)) != len(nums):
        flags.add("repeated-number-check-roles")
    wanted = _wanted(family, stem)
    if set(values) - wanted:
        flags.add("unexpected-role")
    missing = sorted(wanted - values.keys())
    row.update(offers=dict(values), missing=missing, notes=sorted(flags), ambiguous=sorted(ambiguous),
               state="missing" if missing else "ambiguous" if flags else "proposed")
    return row


_SELECT = """
    SELECT d.subject||':'||d.topic, json_extract(i.body,'$.category'),
           json_extract(i.body,'$.stem'), json_extract(i.body,'$.conditions'),
           json_extract(i.body,'$.circuits'),
           json_extract(i.body,'$.ai_analysis.original_question_generation'),
           i.id, i.revision, i.content_hash
    FROM current_items i JOIN documents d ON i.document=d.id
"""


def _read(row):
    if any(not isinstance(s, str) or len(s) > 65536 for s in row[3:]):
        return propose(row[0], row[1], None, [], [], {})
    return propose(*row[:3], *(json.loads(s) for s in row[3:]))


def suggest(db, ref):
    if (type(ref) is not dict or set(ref) != {"item", "revision", "hash", "ordinal"}
            or any(type(ref[k]) is not int or ref[k] < 1 for k in ("revision", "ordinal"))):
        raise ValueError("reference")
    row = db.execute(_SELECT + """
        JOIN occurrences o ON (i.id,i.revision)=(o.item,o.revision)
        WHERE i.id=? AND i.revision=? AND i.content_hash=? AND o.ordinal=?""",
                     (ref["item"], ref["revision"], ref["hash"], ref["ordinal"])).fetchone()
    if not row:
        raise ValueError("missing-or-changed-reference")
    return dict(_read(row[:6]), ref=ref, topic=row[0], db_sha256=c_source.DATABASE)


def compare(proposal, confirmed):
    """Score unambiguous fields independently of item-wide cautions, never amend input."""
    fields = {k: [] for k in ("matched", "mismatch", "missing", "ambiguous", "extra")}
    for k, target in confirmed.items():
        if k in proposal["ambiguous"]:
            fields["ambiguous"].append(k)
        elif k not in proposal["offers"]:
            fields["missing"].append(k)
        else:
            value = proposal["offers"][k][0]["value"]
            numeric = type(value) in (int, float) and type(target) in (int, float)
            same = (numeric or type(value) is type(target)) and value == target
            fields["matched" if same else "mismatch"].append(k)
    fields["extra"] = sorted(set(proposal["offers"]) - set(confirmed))
    return fields


def survey(db, include=()):
    """Count independent items once. Avoid extracting unrelated stems/choices/keys."""
    topics, families, selected = defaultdict(Counter), defaultdict(Counter), []
    for topic, count in db.execute("""
            SELECT d.subject||':'||d.topic, count(*) FROM current_items i
            JOIN documents d ON d.id=i.document GROUP BY 1"""):
        topics[topic].update(items=count, unsupported=count)
    markers = ",".join("?" for _ in _FAMILIES)
    for row in db.execute(_SELECT + f" WHERE d.subject||':'||d.topic IN ({markers}) ORDER BY i.id",
                          tuple(_FAMILIES)):
        lead = _read(row[:6])
        topics[row[0]]["unsupported"] -= 1
        topics[row[0]][lead["state"]] += 1
        if lead["family"]:
            families[lead["family"]].update(["items", lead["state"]])
            if lead["family"] in include:
                item, revision, pin = row[6:]
                events = [dict(ordinal=o, year=y, session=t, number=n)
                          for o, y, t, n in db.execute("""
                              SELECT ordinal, year, session, original_number FROM occurrences
                              WHERE item=? AND revision=? ORDER BY ordinal""", (item, revision))]
                selected.append(dict(item=item, revision=revision, hash=pin, occurrences=events,
                                     topic=row[0], proposal=lead))
    counts = {table: db.execute(f"SELECT count(*) FROM {table} t JOIN current_items i "
                                "ON (t.item,t.revision)=(i.id,i.revision)").fetchone()[0]
              for table in ("occurrences", "targets")}
    return dict(db_sha256=c_source.DATABASE, topics=dict(topics), candidates=dict(families),
                items=sum(t["items"] for t in topics.values()), selected=selected, **counts)


def report(db, jobs, include=()):
    from .c_mutation import _source
    start = time.perf_counter()
    index = survey(db, include)
    scanned = time.perf_counter()
    samples, seen, totals = [], set(), Counter()
    for job in jobs:
        status, head, slot, *_ = _source(job, db)
        if status is not None:
            raise ValueError("not-a-mapped-job")
        ref = head["source"]["ref"]
        identity = digest([head["sitting"], job["number"], job["source_sha256"]])
        if identity in seen:
            continue
        seen.add(identity)
        if ref is None and "paperOnly" in head["source"] and len(slot["candidates"]) == 1:
            ref = {k: slot["candidates"][0][k] for k in ("item", "revision", "ordinal", "hash")}
        if ref is not None:
            proposal = suggest(db, ref)
            if head["source"]["ref"] is None:
                proposal["notes"].append("paper-only-review-index")
                proposal["state"] = "ambiguous"
        else:
            proposal = dict(family=None, offers={}, ambiguous=[], state="no-catalog-lead",
                            notes=["unscorable"], delivery="HOLD")
        scored = compare(proposal, job["spec"])
        totals.update({k: len(v) for k, v in scored.items()})
        samples.append(dict(proposal=proposal, comparison=scored, mapped_family=job["family"],
                            sitting=head["sitting"], number=job["number"], mapping_pin=job["source_sha256"]))
    return dict(schema="authoring-leads-v1", index=index, samples=samples, comparison=dict(totals),
                scope="purposive, non-random pinned mappings only; not an independent official ruling",
                delivery="HOLD", survey_seconds=scanned-start, sample_seconds=time.perf_counter()-scanned)


def main():
    from .c_producer import _json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", action="append", type=Path, default=[])
    parser.add_argument("--family", action="append", choices=sorted({v[0] for v in _FAMILIES.values()}),
                        default=[], help="include private, unconfirmed leads before mapping; repeatable")
    args = parser.parse_args()
    jobs = []
    for path in args.manifest:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024**2:
            raise ValueError("manifest")
        entries = _json(path.read_bytes())
        if not isinstance(entries, list) or len(entries) + len(jobs) > 64:
            raise ValueError("job-count")
        jobs.extend(entries)
    with c_source.readonly(args.database) as db:
        result = report(db, jobs, args.family)
    with c_source._new_file(args.output) as stream:
        stream.write(canonical(result))


if __name__ == "__main__":
    main()
