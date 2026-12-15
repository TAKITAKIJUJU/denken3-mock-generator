"""Screen FINAL learner labels. No answer-dependent permutation or release decision.

A/B are immutable originals. C (modified) may retain a monotone descending
source; flag disorder and preserve the input for review. D authoring defaults
to ascending. Apply a permutation only before freezing a new draft; never
rewrite approved, signed, source, or in-progress exams.
"""
from collections import Counter
from fractions import Fraction
from itertools import groupby
import re
from unicodedata import normalize

# Only strip a separator after a *full match*. Never collapse "1 2", a newline,
# an exponent or a two-column row into an integer. NFKC folds NBSP,
# narrow NBSP and ideographic space into ASCII space; do not fold a table
# delimiter (／) into a fraction slash or e.g. the exponent of 2² into 22.
_PREFIX = {"p": -12, "n": -9, "μ": -6, "m": -3, "c": -2, "d": -1,
           "": 0, "da": 1, "h": 2, "k": 3, "M": 6, "G": 9, "T": 12}
_UNITS = "A V W Ω Hz C F H s m J N T Wb VA var Wh Pa S rad".split()
_SCALES = {p + u: (u, e) for u in _UNITS for p, e in _PREFIX.items()}
_SCALES.update({p + f"m{n}": (f"m{n}", e*n) for n in (2, 3) for p, e in _PREFIX.items()})
_SCALES.update({k: (k, 0) for k in ("", "回", "倍", "%", "°", "℃", "台", "個", "m/s", "m3/s", "t/h")})
_SCALES.update({"turn": ("回", 0), "°C": ("℃", 0)})
_DECIMAL = r"(?:[0-9]{1,3}(?:(?:,[0-9]{3})+|(?: [0-9]{3})+)|[0-9]+)(?:[.][0-9]+)?|[.][0-9]+"
_SCALAR = re.compile(
    rf"([+-]?(?:{_DECIMAL}))(?: */ *([+-]?(?:{_DECIMAL})))?"
    r"(?: *(?:[eE]|[×*] *10 *\^) *([+-]?[0-9]{1,3}))?"
    r" *(?:\[([^\[\]]+)\]|([a-zA-ZμΩ%°℃回倍台個0-9/]*))\Z")
_SUPER = re.compile(r"([×*] *10 *)([⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")
_COMPOUND = re.compile(r"[|・、;→←／]|, +")
_FORMULA = re.compile(r"[∠√±π¬=<>≤≥≠≈∝∞∥]|[0-9)] *[+-] *[ij0-9(]|[0-9)] *[×*] *(?!10 *\^)[0-9(]|(?:^|[0-9]) *[ij](?:[0-9 A-Z]|$)|[A-Za-z)] *[+*/-] *[A-Za-z(]|(?:sin|cos|tan) *[θω(]")
_SCALAR_LIKE = re.compile(r"[+-]?[.0-9][0-9., /+\-×*^a-zA-ZμΩ%°℃回倍台個\[\]]*\Z")
_INVISIBLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff\ud800-\udfff]")
_EXPLICIT = re.compile(r"(?:正答|正解|正しい答え|正しい選択肢)\s*(?:は|:|=|[1-5])|"
                       r"(?:^|[^a-z0-9_])(?:correct(?:[_-]?choice)?|answer[_-]?key)(?![a-z0-9_])|"
                       r"data-(?:answer|correct|solution|rationale)(?:[-_:]|\s*=)", re.I | re.ASCII)


def _canonical(s):
    return normalize("NFKC", s).replace("−", "-").replace("⁄", "/").strip()


def _digits(s):
    return s.replace(",", "").replace(" ", "")


def _quantity(raw):
    if len(raw) > 128 or _INVISIBLE.search(raw):
        return None
    # Mixed numbers, powers, and multiple columns need review in context.
    if "／" in raw or re.search(r"[0-9０-９][¼½¾⅐-⅞]", raw):
        return None
    raw = _SUPER.sub(r"\1^\2", raw)
    if re.search(r"[0-9０-９][⁰¹²³⁴⁵⁶⁷⁸⁹]", raw):
        return None
    m = _SCALAR.fullmatch(_canonical(raw))
    if not m:
        return None
    num, den, exp, bracket, unit = m.groups()
    suffix = (bracket or unit or "").strip().replace("ohm", "Ω")
    if bracket is not None and not suffix:
        return None
    if suffix.startswith("u"):
        suffix = "μ" + suffix[1:]
    if suffix not in _SCALES:
        return None
    base, scale = _SCALES[suffix]
    power = int(exp or 0)
    divisor = Fraction(_digits(den or "1"))
    if abs(power) > 36 or not divisor:
        raise ValueError("invalid_display_scalar")
    x = Fraction(_digits(num)) / divisor * Fraction(10)**(power + scale)
    return x, base, suffix, num


def inspect_choices(options, *, mode="D", correct=None, ids=None, expected_id=None, figure=""):
    """Return private diagnostics only. correct is 1-based, permutation 0-based.

    Supplying an independent expected_id validates displayed key correspondence.
    Neither that check nor monotonicity proves the key is physically correct.
    """
    if (mode not in ("A", "B", "C", "D") or not isinstance(options, (list, tuple))
            or len(options) != 5 or not all(isinstance(v, str) and len(v) <= 8000 and v.strip() for v in options)
            or (correct is not None and (type(correct) is not int or not 1 <= correct <= 5))
            or (ids is not None and (not isinstance(ids, (list, tuple)) or len(ids) != 5
                 or not all(isinstance(i, str) and i.strip() for i in ids) or len(set(ids)) != 5))
            or (expected_id is not None and (ids is None or correct is None))):
        raise ValueError("invalid_display_contract")
    err, warn = [], []
    if expected_id is not None and ids[correct-1] != expected_id:
        err.append("E_DISPLAY_KEY")
    texts = [_canonical(x) for x in options]
    if len(set(texts)) != 5:
        err.append("E_DUPLICATE_LABEL")
    if any(_EXPLICIT.search(x) for x in [*texts, _canonical(figure)]):
        err.append("E_EXPLICIT_CUE")
    if any(_INVISIBLE.search(x) for x in options):
        err.append("E_CONTROL_LABEL")
    nums = []
    for x in options:
        try:
            nums.append(_quantity(x))
        except ValueError:
            err.append("E_INVALID_SCALAR")
            nums.append(None)
    perm, values, order = list(range(5)), [], None
    if all(nums):
        kind = "numeric"
        values, units, suffix, digits = zip(*nums, strict=True)
        if len(set(units)) != 1:
            err.append("E_INCOMPATIBLE_UNIT")
        elif len(set(values)) != 5:
            err.append("E_EQUIVALENT_DISPLAY")
        else:
            asc = sorted(range(5), key=values.__getitem__)
            order = "ascending" if asc == perm else "descending" if asc[::-1] == perm else "disordered"
            if mode == "D":
                perm = asc
                if order != "ascending":
                    err.append("E_NUMERIC_ORDER")
            elif mode == "C" and order == "disordered":
                warn.append("W_SOURCE_ORDER_REVIEW")
            if correct is not None:
                j = correct-1
                rest = values[:j] + values[j+1:]
                if order == "disordered" and list(rest) in (sorted(rest), sorted(rest, reverse=True)):
                    warn.append("W_KEY_ORDER_CUE")
                spans = sorted(abs(t-y) for t in rest for y in rest if t != y)
                if min(abs(t-values[j]) for t in rest) > 4*spans[len(spans)//2]:
                    warn.append("W_KEY_RANGE_CUE")
                features = {
                    "UNIT": suffix, "SIGN": [x[:1] if x[:1] in "+-" else "" for x in digits],
                    "DIGITS": [len(re.sub("[^0-9]", "", x)) for x in digits],
                    "DECIMALS": [len(x.partition(".")[2]) for x in digits],
                }
                for name, seq in features.items():
                    if seq.count(seq[j]) == 1 and len(set(seq)) == 2:
                        warn.append("W_KEY_" + name + "_CUE")
    else:
        # A mixed vector such as (+x,-x), (0,0), ... is not five numbers.
        vector = all("," in x for x in texts) and any(re.search("[xyij]", x) for x in texts)
        kind = ("compound" if vector or all(_COMPOUND.search(x) or "／" in raw
                for x, raw in zip(texts, options)) else "mixed" if any(nums) else "text")
        for x, raw, num in zip(texts, options, nums):
            if re.fullmatch(r"[+-]?(?:nan|inf(?:inity)?)", x, re.I | re.ASCII):
                err.append("E_INVALID_SCALAR")
            if (num is None and not vector and "／" not in raw and not _FORMULA.search(x)
                    and _SCALAR_LIKE.fullmatch(x)):
                err.append("E_INVALID_SCALAR")
        if kind == "mixed":
            warn.append("W_MIXED_DISPLAY")
        if kind in ("compound", "mixed") or any(
                re.match(r"^[+\-]?[.0-9]", x) or _FORMULA.search(x) for x in texts):
            warn.append("W_NONSINGLE_REVIEW")
        if correct is not None:
            lengths = list(map(len, texts))
            median = sorted(lengths)[2]
            if lengths[correct-1] > 2*median or 2*lengths[correct-1] < median:
                warn.append("W_KEY_LENGTH_CUE")
            flags = [bool(re.search(r"必ず|限り|ただし|原則|例外|全て|いかなる|のみ|一切|常に", t)) for t in texts]
            if flags.count(flags[correct-1]) == 1:
                warn.append("W_KEY_QUALIFIER_CUE")
    return {"kind":kind, "values":list(map(str, values)), "order":order, "permutation":perm,
            "review_required":bool(err or "W_NONSINGLE_REVIEW" in warn or "W_SOURCE_ORDER_REVIEW" in warn),
            "errors":list(dict.fromkeys(err)), "warnings":warn}


def ordered_choices(options, ids, answer_id, rationales):
    """Return a new D draft only. Never discard ID/rationale associations."""
    report = inspect_choices(options, ids=ids)
    if (set(report["errors"]) - {"E_NUMERIC_ORDER"} or answer_id not in ids
            or not isinstance(rationales, (list, tuple)) or len(rationales) != 5
            or any(not isinstance(r, str) or not r.strip() for r in rationales)):
        raise ValueError("unusable_display_choices")
    order = report["permutation"]
    labels, stable, notes = ([xs[i] for i in order] for xs in [options, ids, rationales])
    correct = stable.index(answer_id)+1
    report = inspect_choices(labels, ids=stable, correct=correct, expected_id=answer_id)
    if report["errors"]:
        raise ValueError("display_choice_integrity")
    return {"options":labels, "ids":stable, "choice":correct, "rationale":notes, "report":report}


def position_review(positions):
    """Diagnostic only; call separately for every graded selection path."""
    if not positions or any(type(i) is not int or not 1 <= i <= 5 for i in positions):
        raise ValueError("invalid_display_positions")
    counts = Counter(positions)
    run = max(len(list(group)) for _, group in groupby(positions))
    flags = []
    if run >= 3:
        flags.append("W_ANSWER_POSITION_RUN")
    if max(counts.values()) >= 4 and 5*max(counts.values()) > 2*len(positions):
        flags.append("W_ANSWER_POSITION_CONCENTRATION")
    return {"counts":dict(counts), "longest_run":run, "warnings":flags}


def numeric_draft(item):
    """Derive a fresh numeric D revision by moving entire typed choice records."""
    if item.kind != "numeric":
        return item
    from .choices import choice_label, numeric_issue
    draft = item.model_copy(deep=True)
    for part in draft.parts:
        if numeric_issue(part):
            raise ValueError("invalid_numeric_draft")
        options = [choice_label(c, part.places, numeric=True, significant=part.significant)
                   for c in part.choices]
        by_id = {c.id: c for c in part.choices}
        result = ordered_choices(options, list(by_id), part.answer, [c.rationale for c in part.choices])
        if result["report"]["kind"] != "numeric":
            raise ValueError("unsupported_numeric_display")
        part.choices = [by_id[k] for k in result["ids"]]
        if numeric_issue(part):
            raise ValueError("invalid_permuted_draft")
    return draft


def projection_checks(item, projection, mode):
    """Verify actual ordered public labels, IDs, key and rationales if projected.

    Does not solve the problem. Run the subject-specific verifier as well.
    """
    from .exam import option_id
    from .choices import choice_label, numeric_issue
    reports = []
    for part, row in zip(item.parts, projection["parts"], strict=True):
        if ("points" in row and (type(row["points"]) is not int or row["points"] != part.points)
                or row.get("id", part.id) != part.id or list(row.get("columns") or []) != list(part.choice_columns or [])):
            raise ValueError("display_part")
        if item.kind == "numeric" and numeric_issue(part):
            raise ValueError("display_verifier")
        ids = [c["id"] for c in row["choices"]]
        labels = [c["text"] for c in row["choices"]]
        if ids != [option_id(item.id, part.id, c.id) for c in part.choices]:
            raise ValueError("display_identity")
        if "rationales" in row and row["rationales"] != [c.rationale for c in part.choices]:
            raise ValueError("display_rationale")
        # The generator's significant figures, unit conversions and rounding
        # remain authoritative. Compare numbers after normalising Ω vs ohm etc.
        for original, projected in zip(part.choices, row["choices"], strict=True):
            if item.kind == "numeric":
                if projected.get("math") or projected.get("cells"):
                    raise ValueError("display_quantity")
                source = choice_label(original, part.places, numeric=True, significant=part.significant)
                a, b = _quantity(source), _quantity(projected["text"])
                if a is None or b is None or a[:2] != b[:2]:
                    raise ValueError("display_quantity")
            elif (original.text != projected["text"] or
                  part.choice_columns and projected["cells"] != original.text.split("｜")):
                raise ValueError("display_text")
        answer_id = option_id(item.id, part.id, part.answer)
        key = row.get("correct", ids.index(answer_id) + 1)
        report = inspect_choices(labels, mode=mode, correct=key, ids=ids, expected_id=answer_id,
                                 figure=str(projection.get("figure") or ""))
        if report["errors"]:
            raise ValueError("display_choice_integrity")
        reports.append(report)
    return reports
