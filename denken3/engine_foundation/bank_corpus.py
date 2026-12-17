"""Owner-side lexical comparison. This module contains no exam or answer text.

An entry is one registered *occurrence*, not necessarily an independent work.
The optional components permit B subprompts to be compared without dilution
by the other questions on the same page. Only the maximum score is returned.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

_FIELD = "\u241e"
_NUMBER = re.compile(r"(?:\d+(?:[.,]\d+)*|\.\d+)(?:[eE][+\-]?\d+)?")
_IGNORABLE = frozenset(".,;:!?、。・「」『』〔〕【】()[]{}'\"")


@lru_cache(maxsize=8192)
def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.translate(str.maketrans({"−":"-", "‐":"-", "μ":"µ"}))
    text = _NUMBER.sub("#", text)
    return "".join(c for c in text if not c.isspace() and c not in _IGNORABLE)


def _check_text(text):
    if (not isinstance(text,str) or not text.strip() or _FIELD in text or
        not any(c.isalpha() for c in text)):
        raise ValueError("absent or malformed comparison text")
    return text


def load_corpus(path: str | Path, *, expected_count: int = 579,
                expected_sha256: str | None = None) -> tuple[str,...]:
    """Fail closed on missing/duplicate occurrence, unreadable body or wrong count.

    Inputs are private JSONL: id, stem, optional prompts (strings); repeated
    text at distinct official positions is legitimate. No choices/keys needed.
    An independent byte pin can additionally be supplied at the call site.
    """
    raw = Path(path).read_bytes()
    if expected_sha256 is not None and hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("corpus byte digest mismatch")
    if type(expected_count) is not int or expected_count <= 0:
        raise ValueError("invalid required occurrence count")
    entries=[]; seen=set()
    for line in raw.decode("utf-8").splitlines():
        row=json.loads(line)
        if not isinstance(row,dict) or not set(row) <= {"id","stem","prompts","basis"}:
            raise ValueError("malformed corpus row")
        rid=row.get("id")
        if not isinstance(rid,str) or not rid.strip() or rid in seen:
            raise ValueError("absent or duplicate occurrence ID")
        seen.add(rid)
        stem=_check_text(row.get("stem"))
        prompts=row.get("prompts",[])
        if not isinstance(prompts,list):
            raise ValueError("malformed subprompt list")
        fields=dict.fromkeys([stem,*[_check_text(t) for t in prompts]])
        entries.append(_FIELD.join(fields))
    if len(entries)!=expected_count:
        raise ValueError("wrong number of corpus positions")
    return tuple(entries)


def max_similarity(stem: str, corpus: tuple[str,...]) -> float:
    """0..100, maximum normalized Indel similarity (or exact long containment).

    No token splitting on spaces for Japanese. Neutralizing numerical values
    catches number-only mutations; this is not a circuit-isomorphism test.
    Exact long normalized containment additionally catches prose padded with
    extra conditions. Short shared labels alone never trigger containment.
    """
    from rapidfuzz.fuzz import ratio
    candidate=_normalize(_check_text(stem))
    best=0.
    for record in corpus:
        fields=tuple(_normalize(_check_text(s)) for s in record.split(_FIELD))
        stem0=fields[0]
        windows=[stem0,*fields[1:],*(stem0+p for p in fields[1:])]
        for ref in windows:
            if min(len(ref),len(candidate))>=32 and (ref in candidate or candidate in ref):
                return 100.
            best=max(best,ratio(candidate,ref,score_cutoff=best))
            if best==100:
                return 100.
    return best
