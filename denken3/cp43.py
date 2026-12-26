"""CP43 private build. The approval ledger is an external input, never author data."""

import hashlib
import json
import re
from xml.etree import ElementTree as ET

import jsonschema
from latex2mathml.converter import convert


def obj(**fields):
    return dict(
        type="object",
        properties=fields,
        required=list(fields),
        additionalProperties=False,
    )


def arr(item, minimum=1):
    return dict(type="array", items=item, minItems=minimum)


def enum(*args):
    return {"enum": list(args)}


def union(*args):
    return {"oneOf": list(args)}


def optional(s):
    return union(s, {"type": "null"})


text = {"type": "string", "minLength": 1}
string = {"type": "string"}
index = {"type": "integer", "minimum": 1}
sha = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
identity = dict(
    content_id={
        "type": "string",
        "pattern": r"^(past|mock|mock-test):(theory|power|law):[a-zA-Z0-9._:-]+$",
    },
    source_kind=enum("past_exam", "original_mock", "original_mock_pilot"),
    subject=enum("theory", "power", "law"),
    sub_question=enum(None, "a", "b"),
)
lines = arr(obj(label=string, latex=text), 0)


def block(kind, **keys):
    return obj(type=enum(kind), **keys)


blocks = union(
    block("conclusion", label=text, summary=text, strategy_reason=string),
    block("conclusion", label=text, text=text, subtext=string),
    block("figure_card", asset_id=text, caption=string, annotation=string),
    block("figure_card", asset_id=text, title=text, caption=string, annotation=string),
    block("diagram", asset_id=text, title=text),
    block(
        "symbols",
        title=text,
        items=arr(
            union(
                obj(symbol_latex=text, meaning=text, unit=string),
                obj(symbol=text, meaning=text),
            )
        ),
    ),
    block(
        "step",
        step_no=index,
        heading=text,
        intent=string,
        math_lines=lines,
        takeaway=string,
    ),
    block(
        "step",
        step_no=index,
        heading=text,
        body=string,
        math_lines=lines,
        takeaway=string,
    ),
    block("math_display", title=text, math_lines=lines),
    block("look_list", title=text, items=arr(text)),
    block("callout", title=text, tone=text, body=text),
    block("callout", title=text, variant=text, body=text),
    block("concept", title=text, body=text, physical_meaning=string),
    block("concept", title=text, body=text),
    block("collapsible_note", summary=text, body=text),
    block("collapsible_note", summary=text, body=text, math_lines=lines),
    block("compare_table", title=text, headers=arr(text), rows=arr(arr(string))),
    block(
        "choice_audit",
        title=text,
        select_mode=text,
        choices=arr(
            obj(ordinal=index, verdict=text, reason=text, correction=optional(string))
        ),
    ),
    block(
        "choice_audit",
        title=text,
        items=arr(
            union(
                obj(index={"type": "integer"}, label=text, verdict=text, reason=text),
                obj(
                    index={"type": "integer"},
                    label=text,
                    verdict=text,
                    reason=text,
                    correction=string,
                ),
            )
        ),
    ),
    block(
        "law_box",
        law_name=text,
        article_ref=text,
        reference_date=text,
        status_tag=text,
        summary=text,
        purpose=text,
        conditions_exceptions=arr(text),
        amendment_note=string,
        source_url=enum(None),
    ),
)
prov = dict(
    tier=text,
    origin_sources=arr(union(text, obj(kind=text, ref=text, note=string))),
    law_reference_date=optional(text),
    revision=index,
    updated_at=text,
    audit_status=text,
    audit_input_hash=sha,
)
asset = obj(
    kind=enum("aux_diagram", "svg"),
    src_key={"type": "string", "pattern": r"^assets/[a-zA-Z0-9_-]+\.svg$"},
    alt=text,
    source_label=string,
    width=index,
    height=index,
    zoomable={"type": "boolean"},
)
tab = obj(headline=text, blocks=arr(blocks))
author = obj(
    schema=enum("explanation-blocks/v2"),
    schema_version=enum("2.0.0", "2.0.0-provisional"),
    **identity,
    question_type=enum(
        "calculation",
        "knowledge",
        "circuit",
        "hybrid",
        "chained_b_calculation",
        "elective_b",
    ),
    default_tab=enum("detailed"),
    provenance=union(
        obj(**prov),
        obj(
            **prov,
            release_status=text,
            problem_master_hash=sha,
            engine_family=text,
            seed=optional({"type": "integer"}),
            generator_model=text,
            prompt_version=text,
        ),
    ),
    assets=dict(
        type="object",
        propertyNames={"pattern": "^[a-zA-Z0-9_-]+$"},
        additionalProperties=asset,
    ),
    tabs=obj(detailed=tab, fast=tab),
)

author["properties"]["chained_context"] = obj(
    parent_major_id=text,
    upstream_slot_id=text,
    inherited_values=arr(obj(symbol=text, display_value=text, unit=text)),
)
# Strict compiled vocabulary. Neither arbitrary author metadata nor URLs go to the browser.
run = union(obj(text=text), obj(math=text))
row = arr(run, 0)
panel = obj(
    kind=enum(*sorted({x["properties"]["type"]["enum"][0] for x in blocks["oneOf"]})),
    heading=row,
    rows=arr(row, 0),
    table=arr(arr(row), 0),
    image=optional(obj(svg=text, alt=text)),
)
page = obj(headline=row, blocks=arr(panel))
compiled = obj(
    schema=enum("cp43-compiled/1"),
    **identity,
    revision=index,
    binding=sha,
    status=enum("isolated", "approved"),
    tabs=obj(detailed=page, fast=page),
)
for schema in [author, compiled]:
    schema["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    jsonschema.Draft202012Validator.check_schema(schema)


def digest(data):
    return hashlib.sha256(
        data
        if isinstance(data, bytes)
        else json.dumps(
            data,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode()
    ).hexdigest()


def validate(schema, data):
    error = next(jsonschema.Draft202012Validator(schema).iter_errors(data), None)
    if error:
        raise ValueError(
            "schema mismatch at " + "/".join(map(str, error.absolute_path))
        )


MATH = "math mrow mn mi mo mtext mfrac msub msup msubsup mroot msqrt mover munder munderover mspace mtable mtr mtd mstyle mpadded mphantom menclose".split()
SVG = (
    "svg g title desc rect line path circle ellipse polyline polygon text tspan".split()
)
ATTR = (
    "viewBox width height role aria-label x y x1 x2 y1 y2 dx dy cx cy r rx ry points d fill fill-opacity stroke stroke-width stroke-dasharray stroke-linecap stroke-linejoin text-anchor font-size font-weight font-family transform dominant-baseline"
).split()
MATTR = "display mathvariant stretchy fence separator form accent accentunder lspace rspace minsize maxsize movablelimits largeop width height depth linethickness columnalign rowspacing columnspacing displaystyle scriptlevel notation".split()


def markup(raw, is_math):
    raw = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    if re.search(r"<!|<\?|[\x00-\x08]", raw) or len(raw) > 524288:
        raise ValueError("unsafe XML")
    root = ET.fromstring(raw)
    ns = "{http://www.w3.org/" + ("1998/Math/MathML}" if is_math else "2000/svg}")
    if root.tag != ns + ("math" if is_math else "svg"):
        raise ValueError("namespace")
    for node in root.iter():
        if not node.tag.startswith(ns) or node.tag[len(ns) :] not in (
            MATH if is_math else SVG
        ):
            raise ValueError("unknown graphics node")
        for k, v in node.attrib.items():
            if k not in (MATTR if is_math else ATTR) or re.search(
                r"url\s*\(|[<>\\]|://|javascript:|data:", v, re.I
            ):
                raise ValueError("unsafe graphics attribute " + k)
            if k in ("fill", "stroke") and not re.fullmatch(
                r"#[0-9a-fA-F]{3,8}|none|black|white|currentColor", v
            ):
                raise ValueError("paint")
    return raw


def plain(s):
    if re.search(
        r"<\s*[/!?a-zA-Z][^>]*>|(?:https?|javascript|data):|[\x00-\x08\x0b-\x1f]",
        s,
        re.I,
    ):
        raise ValueError("unsafe text")
    return s


def formula(source):
    if re.search(
        r"\\(href|url|html|style|require|include|input|class|def|newcommand|color|unicode)|<\s*/?[a-zA-Z]+(?:\s+[^>]*)?>",
        source,
        re.I,
    ):
        raise ValueError("unsupported formula")
    if source.count("{") != source.count("}") or not source.strip():
        raise ValueError("incomplete formula")
    source = source.replace("<", r"\lt ").replace(">", r"\gt ")
    return {"math": markup(convert(source), True)}


def inline(s):
    terms = s.split("$")
    if len(terms) % 2 == 0:
        raise ValueError("unbalanced inline math")
    return [
        formula(v) if i % 2 else {"text": plain(v)} for i, v in enumerate(terms) if v
    ]


def compile_block(b, assets):
    kind = b["type"]
    head = next((b[k] for k in ("heading", "title", "label") if k in b), "")
    if kind == "step":
        head = f"{b['step_no']}. " + head
    if kind == "collapsible_note":
        head = b["summary"]
    image = None
    if "asset_id" in b:
        image = assets[b["asset_id"]]
    rows = []
    for key in (
        "text",
        "subtext",
        "law_name",
        "article_ref",
        "reference_date",
        "status_tag",
        "summary",
        "strategy_reason",
        "purpose",
        "conditions_exceptions",
        "amendment_note",
        "intent",
        "body",
        "physical_meaning",
        "caption",
        "annotation",
        "items",
        "choices",
        "math_lines",
        "takeaway",
    ):
        if key not in b or key == "summary" and kind == "collapsible_note":
            continue
        v = b[key]
        for x in v if type(v) == list else [v]:
            if isinstance(x, str):
                r = inline(x)
            elif "latex" in x:
                r = inline(x["label"]) + [formula(x["latex"])]
            elif "symbol_latex" in x:
                r = [formula(x["symbol_latex"])] + inline(
                    "　" + x["meaning"] + " " + x["unit"]
                )
            elif "symbol" in x:
                r = inline(x["symbol"] + "　" + x["meaning"])
            else:
                r = inline(
                    str(x.get("label") or x.get("ordinal"))
                    + "　"
                    + x["verdict"]
                    + "　"
                    + x["reason"]
                    + " "
                    + (x.get("correction") or "")
                )
            if r:
                rows.append(r)
    table = []
    if "headers" in b:
        if any(len(r) != len(b["headers"]) for r in b["rows"]):
            raise ValueError("ragged table")
        table = [[inline(v) for v in r] for r in [b["headers"], *b["rows"]]]
    return dict(kind=kind, heading=inline(head), rows=rows, table=table, image=image)


def build(doc, read_asset, *, ledger=None):
    validate(author, doc)
    cid = doc["content_id"]
    p = doc["provenance"]
    kind, sub, *suffix = cid.split(":")
    if (
        sub != doc["subject"]
        or kind
        != {
            "past_exam": "past",
            "original_mock": "mock",
            "original_mock_pilot": "mock-test",
        }[doc["source_kind"]]
    ):
        raise ValueError("identity")
    if (suffix[-1] if suffix[-1] in ("a", "b") else None) != doc["sub_question"]:
        raise ValueError("part")
    images = {}
    pins = {}
    for k, a in doc["assets"].items():
        raw = read_asset(a["src_key"])
        pins[k] = digest(raw)
        images[k] = dict(alt=plain(a["alt"]), svg=markup(raw.decode(), False))
    result = dict(
        schema="cp43-compiled/1",
        revision=p["revision"],
        **{k: doc[k] for k in identity},
        binding=digest([cid, p["audit_input_hash"]]),
        status="isolated",
        tabs={},
    )
    for name, t in doc["tabs"].items():
        result["tabs"][name] = dict(
            headline=inline(t["headline"]),
            blocks=[compile_block(b, images) for b in t["blocks"]],
        )
    if ledger is not None:
        r = ledger[cid]
        if (
            kind == "mock-test"
            or p["audit_status"] != "approved"
            or any(r[k] != doc[k] for k in identity)
            or r["revision"] != p["revision"]
            or r["input"] != p["audit_input_hash"]
            or r["author"] != digest(doc)
            or r["assets"] != pins
            or r["status"] != "approved"
            or not all(
                r[key] is True
                for key in ("solution", "units", "signs", "equations", "educational")
            )
            or (
                sub == "law"
                and (
                    not p["law_reference_date"] or r["as_of"] != p["law_reference_date"]
                )
            )
            or (
                kind == "mock"
                and (
                    p.get("problem_master_hash") != r["master"]
                    or p.get("release_status") != "approved_live"
                )
            )
        ):
            raise ValueError("approval mismatch")
        result.update(binding=r["binding"], status="approved")
    validate(compiled, result)
    return result


def compile_mock(master, verified, doc, read_asset, *, ledger=None):
    """Immutable adapter for Gemini 1.0.0-provisional and independent receipts.

    The provider's hash is opaque. Also pin the entire local input for live builds.
    Neither reviewer flags nor the expected answer may come from authoring.
    """
    pilot = master["release_status"] == "non_delivery_pilot"
    if not pilot and (
        ledger is None
        or master["release_status"] != "approved_live"
        or verified["status"] != "verified"
        or verified["input_digest"] != digest(master)
    ):
        raise ValueError("unverified master")
    if (
        pilot != (doc["source_kind"] == "original_mock_pilot")
        or (not pilot and doc["source_kind"] != "original_mock")
        or not all(
            master[k] == doc[k] == verified[k]
            for k in ("subject", "question_type", "content_id")
        )
        or master["sub_question"] != doc["sub_question"]
        or master.get("chained_context") != doc.get("chained_context")
        or master.get("chained_context") != verified.get("chained_context")
        or master.get("solver_trace") != verified.get("solver_trace")
        or master.get("law_reference_date") != verified.get("law_reference_date")
        or (
            master.get("law_reference_date") != doc["provenance"]["law_reference_date"]
            and not (
                pilot
                and master["subject"] == "law"
                and master["question_type"] == "chained_b_calculation"
                and master.get("law_reference_date") is None
                and doc["provenance"]["law_reference_date"] == "2026-04-01"
            )
        )
    ):
        raise ValueError("mock facts mismatch")
    for name, field in (
        ("seed", "seed"),
        ("family", "engine_family"),
        ("problem_master_hash", "problem_master_hash"),
        ("release_status", "release_status"),
    ):
        if doc["provenance"][field] != master[name]:
            raise ValueError("mock identity changed")
    choices = master["choices"]
    key = master["answer_index"]
    if (
        type(key) != int
        or key not in range(5)
        or key != verified["answer_index"]
        or verified["problem_master_hash"] != master["problem_master_hash"]
        or [x["index"] for x in choices] != list(range(5))
        or len(set(x["id"] for x in choices)) != 5
        or len(set(x["text"] for x in choices)) != 5
        or choices[key]["text"] != verified["expected_choice_text"]
    ):
        raise ValueError("mock key mismatch")
    if not pilot:
        record = ledger[doc["content_id"]]
        if any(
            master[k] != record[k]
            for k in ("formal_major_id", "formal_slot_id", "points")
        ):
            raise ValueError("slot mismatch")
    return build(doc, read_asset, ledger=ledger)


def verify_balance(left, right, unit):
    """Verified solver quantities only. Never evaluate author-supplied Python or TeX."""
    import math

    if not left.check(right.dimensionality):
        raise ValueError("dimension")
    a, b = left.to(unit).magnitude, right.to(unit).magnitude
    if (
        not math.isfinite(a)
        or not math.isfinite(b)
        or not math.isclose(a, b, abs_tol=0, rel_tol=1e-12)
    ):
        raise ValueError("signed equation mismatch")


if __name__ == "__main__":
    import sys

    schema = {"author": author, "compiled": compiled}[sys.argv[1]]
    print(json.dumps(schema, ensure_ascii=False, indent=2))
