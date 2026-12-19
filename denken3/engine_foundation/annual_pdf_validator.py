"""Read-only, independent eight-axis structural audit for 年度別過去問改変模試.

Call ``assess_independent`` with separate review records and a *trusted*,
external registry entry, never pins created from the submitted profiles by the
request handler. The registry anchors one specific sitting/question, official
paper, candidate, page/text locator, and the two independent review receipts.
Its issuer is responsible for source authenticity, reviewer independence, and
inspecting the actual figures and dependencies; checksums alone do not establish
any of those. No registry entries, PDFs or extracts are bundled here. A valid
structural match neither approves supply nor measures empirical difficulty.
"""
from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import re
import unicodedata

from . import annual_workload as aw

_POS = re.compile(r"[A-Za-z0-9_.-]+(?::[A-Za-z0-9_.-]+)*:[1-9][0-9]*\Z")
_NO_DEP = {'none', 'independent', 'standalone'}
_UNKNOWN = aw.UNREVIEWED | {'none'}
_DIAGRAM = re.compile(r'(?:^|[-_])(?:figure|diagram|waveform|schematic|phasor|graph|plot|drawing|circuit-diagram)(?:$|[-_])')


def _hold(reason):
    return aw.Result('HOLD', (reason,))


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _keys(obj, required, optional=()):
    return type(obj) is dict and set(required) <= set(obj) <= set(required) | set(optional)


def _slug(value):
    return type(value) is str and aw.LEVEL.fullmatch(value) and value not in _UNKNOWN


def _sha(value):
    return type(value) is str and aw.SHA.fullmatch(value)


def _positive(n):
    return type(n) is int and n > 0


def _list(x):
    return type(x) is list


def _norm(text):
    # Only for locating literal fragments across PDF layout whitespace/glyph variants.
    return ''.join(unicodedata.normalize('NFKC', text).split())


def _text(value):
    return type(value) is str and bool(_norm(value))


def _numeric_literal(literal):
    """Conservatively support one finite decimal magnitude and an optional common unit."""
    _require(_text(literal) and len(literal) <= 160, 'bad-numerical-witness')
    norm = _norm(literal).replace('−', '-')
    m = re.fullmatch(r'([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,4})?)([A-Za-zµμΩΩ%°・/²³]*)', norm)
    _require(m, 'unsupported-numerical-witness')
    return Decimal(m.group(1)), m.group(2)


def load_profile(raw):
    """Strict JSON input. Never rely on a last-key-wins decoder for review records."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            _require(key not in result, 'duplicate-json-key')
            result[key] = value
        return result
    def invalid(_):
        raise ValueError('nonfinite-json-number')
    _require(isinstance(raw, (str, bytes)), 'profile-input-not-json')
    obj = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    side = obj.get('side') if type(obj) is dict else None
    _profile(obj, side)
    return obj


def _axes(axis):
    _require(_keys(axis, aw.AXES), 'eight-axes-required')
    for key in aw.AXES:
        v = axis[key]
        _require(_list(v) and len(v) > 0 and all(_slug(x) or x == 'none' for x in v), 'invalid-axis-vector')
        _require('none' not in v or (len(v) == 1 and key not in aw.NONEMPTY), 'invalid-none-axis')


def _figure(fig):
    _require(_keys(fig, ('geometry', 'labels')) and _list(fig['geometry']) and _list(fig['labels']), 'invalid-figure')
    ids, labels, references = set(), set(), []
    for g in fig['geometry']:
        _require(_keys(g, ('id', 'kind', 'anchors')) and _slug(g['id']) and _slug(g['kind'])
                 and _list(g['anchors']) and all(_slug(x) for x in g['anchors']), 'invalid-geometry')
        _require(g['id'] not in ids and g['id'] not in g['anchors'] and len(set(g['anchors'])) == len(g['anchors']), 'invalid-geometry-anchor')
        ids.add(g['id']); references.extend(g['anchors'])
    _require(set(references) <= ids, 'unresolved-geometry-anchor')
    for lab in fig['labels']:
        _require(_keys(lab, ('id', 'role', 'anchor')) and _slug(lab['id']) and _slug(lab['role'])
                 and _slug(lab['anchor']) and lab['anchor'] in ids and lab['id'] not in labels, 'invalid-label')
        labels.add(lab['id'])


def _profile(p, side):
    _require(side in ('source_pdf', 'variant'), 'invalid-profile-side')
    common = ('schema_version','side','position','annotator_id','artifact_sha256','synthetic','parts')
    fields = ('pdf',) if side == 'source_pdf' else ('variant_id', 'source_pdf_sha256')
    _require(_keys(p, common + fields) and p['schema_version'] == '1' and p['side'] == side, 'profile-schema-or-side')
    _require(type(p['position']) is str and _POS.fullmatch(p['position']) and _slug(p['annotator_id'])
             and _sha(p['artifact_sha256']) and type(p['synthetic']) is bool, 'invalid-profile-identity')
    if side == 'source_pdf':
        pdf = p['pdf']
        _require(_keys(pdf, ('page','question_number','corpus_numeric_difference'), ('resolution','numeric_differences'))
                 and _positive(pdf['page']) and _positive(pdf['question_number'])
                 and str(pdf['question_number']) == p['position'].rsplit(':',1)[1]
                 and type(pdf['corpus_numeric_difference']) is bool, 'invalid-pdf-coordinate')
        delta = pdf.get('numeric_differences', [])
        _require(_list(delta) and bool(delta) == pdf['corpus_numeric_difference'], 'numeric-difference-evidence')
        if 'resolution' in pdf or delta:
            _require(pdf.get('resolution') == 'pdf_controls', 'numeric-authority-not-pdf')
        seen = set()
        for row in delta:
            _require(_keys(row, ('quantity','pdf_literal','corpus_literal')) and _slug(row['quantity'])
                     and _text(row['pdf_literal']) and _text(row['corpus_literal'])
                     and re.search(r'\d', row['pdf_literal']) and re.search(r'\d', row['corpus_literal'])
                     and _norm(row['pdf_literal']) != _norm(row['corpus_literal']) and row['quantity'] not in seen, 'bad-numerical-witness')
            pv, pu = _numeric_literal(row['pdf_literal'])
            cv, cu = _numeric_literal(row['corpus_literal'])
            _require(pu == cu and pv != cv, 'non-distinct-or-incomparable-numerical-witness')
            seen.add(row['quantity'])
    else:
        _require(_slug(p['variant_id']) and _sha(p['source_pdf_sha256']), 'missing-variant-source-binding')
    parts = p['parts']
    _require(_list(parts) and all(_keys(q, ('part_id','axes','depends_on','figure')) for q in parts), 'invalid-part-object')
    _require([q['part_id'] for q in parts] in (['main'], ['a','b']), 'invalid-parts-or-order')
    prior = set()
    for q in parts:
        _axes(q['axes']); _figure(q['figure'])
        _require(q['figure']['geometry'] or not any(_DIAGRAM.search(tag) for tag in q['axes']['representations']), 'figure-geometry-missing')
        deps = q['depends_on']
        _require(_list(deps), 'dependency-list-required')
        edges = set()
        for d in deps:
            _require(_keys(d, ('part_id','quantity')) and type(d['part_id']) is str and d['part_id'] in prior and _slug(d['quantity']), 'unresolved-part-dependency')
            edge = (d['part_id'], d['quantity'])
            _require(edge not in edges, 'duplicate-part-dependency'); edges.add(edge)
        tokens = q['axes']['dependency']
        _require((bool(deps) and _NO_DEP.isdisjoint(tokens)) or (not deps and len(tokens) == 1 and tokens[0] in _NO_DEP), 'dependency-axis-contradiction')
        prior.add(q['part_id'])


def _signature(q):
    # Element declaration order is irrelevant; terminal/order within an element isn't.
    return (q['part_id'], sorted((d['part_id'], d['quantity']) for d in q['depends_on']),
            sorted((g['id'], g['kind'], tuple(g['anchors'])) for g in q['figure']['geometry']),
            sorted((lab['id'], lab['anchor'], lab['role']) for lab in q['figure']['labels']))


def compare_annotations(source, candidate):
    """Shape-only comparison, callable on synthetic controls, never an authentic match."""
    try:
        _profile(source, 'source_pdf'); _profile(candidate, 'variant')
        _require(source['position'] == candidate['position'] and candidate['source_pdf_sha256'] == source['artifact_sha256'], 'variant-wrong-source')
        _require(source['artifact_sha256'] != candidate['artifact_sha256'] and source['annotator_id'] != candidate['annotator_id'], 'not-independent')
        def legacy(p):
            return {'sha':p['artifact_sha256'], 'position':p['position'], 'parts':[q['axes'] for q in p['parts']]}
        checked = aw.assess_pair(legacy(source), legacy(candidate), source_sha=source['artifact_sha256'],
                                 variant_sha=candidate['artifact_sha256'], position=source['position'])
        if checked.status != 'STRUCTURE_MATCH':
            return aw.Result('HOLD', checked.reasons)
        _require([_signature(q) for q in source['parts']] == [_signature(q) for q in candidate['parts']], 'figure-or-linkage-drift')
        return aw.Result('AXES_MATCH_ONLY', ())
    except ValueError as e:
        return _hold(str(e))


def _locate_pdf(raw, page, number, text, delta):
    """Read only the pinned physical page. No network, OCR or inferred location."""
    import pymupdf
    _require(raw.startswith(b'%PDF-'), 'not-pdf-bytes')
    loc = _norm(text)
    # The reviewed locator must contain the actual question identifier, not just
    # the number somewhere in a formula. Its occurrence must be unambiguous.
    heading = re.compile(r'(?:question|q|問)[:.\-]?(\d+)(?!\d)', re.I)
    m = heading.match(loc)
    _require(m and int(m.group(1)) == number, 'unbound-question-locator')
    offset = m.end()
    try:
        with pymupdf.open(stream=raw, filetype='pdf') as doc:
            if not doc.is_pdf or doc.needs_pass or doc.is_repaired or not 1 <= page <= doc.page_count:
                return False
            # Not an arbitrary occurrence (e.g. Q15 as a prefix of Q150, or a
            # cross-reference inside Q14). A heading must start an extracted
            # line; never borrow numerical witnesses from a subsequent question.
            blocks = []
            for line in doc[page-1].get_text('text', sort=True).splitlines():
                line = _norm(line)
                found = heading.match(line)
                if found:
                    blocks.append((int(found.group(1)), [line]))
                elif blocks:
                    blocks[-1][1].append(line)
            matching = [''.join(lines) for n, lines in blocks if n == number]
            if len(matching) != 1 or not matching[0].startswith(loc):
                return False
            # Use the *actual complete PDF question region* for token boundaries,
            # not the detached snippet's end: a snippet ending at '7' cannot
            # witness 7 where the PDF actually reads 70 or 7.5.
            body = matching[0][offset:]
            for row in delta:
                literal = re.escape(_norm(row['pdf_literal']))
                token = re.compile(r'(?<![\d.+−-])' + literal + r'(?![\d.])')
                hits = [h for h in token.finditer(body) if h.end() <= len(loc) - offset]
                if len(hits) != 1:
                    return False
            return True
    except (RuntimeError, ValueError, TypeError, OSError):
        return False


def assess_independent(source, candidate, *, pdf_bytes=None, candidate_bytes=None, trust=None):
    """Structural evidence gate; no access to storage, HTTP, approvals, or supplied paths.

    ``trust`` is supplied by *independent authenticated ingestion*, not from
    profiles, the generator, or an uploaded package: provenance, position, page,
    question_number, locator_text, pdf_sha256, candidate_sha256 and two distinct
    source_review/candidate_review receipts {annotator_id,profile_sha256}. The
    profile pin uses annual_workload.digest; the artifact pin is over raw bytes.
    Missing pages/text layers/receipts and synthetic controls are always HOLD.
    """
    try:
        _profile(source, 'source_pdf'); _profile(candidate, 'variant')
        _require(not source['synthetic'] and not candidate['synthetic'], 'synthetic-not-primary-evidence')
        _require(_keys(trust, ('provenance','position','page','question_number','locator_text','pdf_sha256','candidate_sha256','source_review','candidate_review'))
                 and trust['provenance'] == 'official_pdf_review', 'no-independent-trust-entry')
        pdf = source['pdf']
        _require(trust['position'] == source['position'] and _positive(trust['page']) and _positive(trust['question_number'])
                 and trust['page'] == pdf['page'] and trust['question_number'] == pdf['question_number']
                 and _text(trust['locator_text']), 'trust-coordinate-mismatch')
        for p, raw, pin_key, receipt_key in ((source, pdf_bytes, 'pdf_sha256','source_review'), (candidate, candidate_bytes,'candidate_sha256','candidate_review')):
            _require(type(raw) is bytes and raw and _sha(trust[pin_key]) and trust[pin_key] == p['artifact_sha256']
                     and trust[pin_key] == hashlib.sha256(raw).hexdigest(), 'artifact-pin-mismatch')
            receipt = trust[receipt_key]
            _require(_keys(receipt, ('annotator_id','profile_sha256')) and p['annotator_id'] == receipt['annotator_id']
                     and _sha(receipt['profile_sha256']) and receipt['profile_sha256'] == aw.digest(p), 'detached-review-pin-mismatch')
        _require(_locate_pdf(pdf_bytes, trust['page'], trust['question_number'], trust['locator_text'], pdf.get('numeric_differences', [])), 'pdf-page-locator-not-found')
        result = compare_annotations(source, candidate)
        return aw.Result('STRUCTURE_MATCH', ()) if result.status == 'AXES_MATCH_ONLY' else result
    except ValueError as e:
        return _hold(str(e))
