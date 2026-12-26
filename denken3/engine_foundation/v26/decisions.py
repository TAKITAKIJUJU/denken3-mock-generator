"""Compose five distinct judgment patterns, keeping a private evidence trace."""

from itertools import product
from random import Random
import re
from .knowledge import Card, digest, validate


def render(bits, pairs):
    return "　".join(
        f"（{letter}）{labels[int(bit)]}"
        for letter, labels, bit in zip("アイウ", pairs, bits, strict=True)
    )


def combine(base, stem, truth, pairs, seed, sources):
    if (
        len(truth) != 3
        or any(type(v) != bool for v in truth)
        or any(len(set(pair)) != 2 or not all(pair) for pair in pairs)
    ):
        raise ValueError("invalid decision")
    rng = Random(seed)
    alternatives = [b for b in product([False, True], repeat=3) if b != tuple(truth)]
    # Choose a single-error distractor alongside paired misconceptions.
    near = [b for b in alternatives if sum(i != j for i, j in zip(b, truth)) == 1]
    # Avoid making majority vote on each column reveal the key.
    both = [b for b in alternatives if sum(i != j for i, j in zip(b, truth)) == 2]
    labels = [render(b, pairs) for b in (tuple(truth), *both, rng.choice(near))]
    if len(set(labels)) != 5:
        raise ValueError("duplicate labels")
    expected = labels[0]
    rng.shuffle(labels)
    trace = dict(truth=list(truth), pairs=pairs, sources=sources)
    return dict(
        base,
        approval=False,
        format="combination",
        proof=trace,
        id=digest([base["family"], stem, labels, trace]),
        parts=[
            dict(
                stem=stem,
                choices=[dict(id=str(i + 1), text=v) for i, v in enumerate(labels)],
                answer_index=labels.index(expected),
            )
        ],
    )


def decisions(card, draft, seed, as_of):
    """Never accept an AI-authored stem or polarity. Use an externally reviewed card."""
    card = Card.model_validate(card)
    g = validate(draft, {card.id: card}, as_of=as_of)
    p = g["parts"][0]
    if card.mode == "fill":
        return None
    header = re.sub(r"(?:正しい|誤っている)(?:もの|記述)を一つ選べ。$", "", p["stem"])
    if header == p["stem"]:
        return None
    rng = Random(seed)
    opts = rng.sample(p["choices"], 3)
    if len({v["truth"] for v in opts}) == 1:
        opts[0] = p["choices"][p["answer_index"]]
    rng.shuffle(opts)
    header = re.sub(r"のうち、$", "について、", header)
    header = re.sub("に関する記述として、$", "について、", header)
    if not header.endswith(("について、", "。")):
        return None
    stem = header + "次の（ア）～（ウ）の正誤の組合せとして、正しいものを一つ選べ。"
    stem += "".join(f"\n（{l}）{v['text']}" for l, v in zip("アイウ", opts))
    return combine(
        g,
        stem,
        [v["truth"] for v in opts],
        [("誤", "正")] * 3,
        seed,
        [v["fact"] for v in opts],
    )


def verify_combination(g):
    proof = g["proof"]
    (p,) = g["parts"]
    expected = render(proof["truth"], proof["pairs"])
    if [i for i, c in enumerate(p["choices"]) if c["text"] == expected] != [
        p["answer_index"]
    ]:
        raise ValueError("decision mismatch")
