"""Synthetic, non-exam fixtures for content-binding and mutation checks."""
from copy import deepcopy
from .bank_ir import canonical, sha


def fixture(subject="theory", number="1"):
    law = subject == "law"
    dt = "2026-04-01" if law else None
    slot = dict(number=number, points=[6] if law else [5], section="A", group=None)
    rules = dict(profile=dict(subject=subject, legal_reference_day=dt), slots=[slot])
    descriptor = dict(slot, subject=subject, family="synthetic-fixture", topic="sample", skill="fixture",
        secondary=[], category="N", origin="original", legalAsOf=dt, targetNumber=number,
        producer="fixture-producer", id="sample-id", demand="knowledge")
    meta = dict(id=descriptor["id"], family=descriptor["family"], topic=descriptor["topic"],
                secondary=[], demand=dict(skills=["fixture"]), day=dt, legal=law, origin=dict(kind="original"))
    choices = [dict(id=str(i), text=f"fixture-{i}", math="", cells=[]) for i in range(5)]
    row = dict(number=number, stem="fixture", figure="", solution_figure="withheld", parts=[
        dict(number="", points=slot["points"][0], prompt="synthetic", correct=1, columns=[], choices=choices,
             lines=["hidden-fixture"], formula="", teaching=dict(basis="withheld"))])
    obj = dict(row=row, meta=meta)
    descriptor["digest"] = sha(canonical(obj))
    return descriptor, obj, rules


def mutate(data, path, value):
    out = deepcopy(data)
    parent = out
    for key in path[:-1]:
        parent = parent[key]
    parent[path[-1]] = value
    return out


# Rehash mutations by default to ensure the validator tests more than SHA.
def faults():
    d, obj, rules = fixture("law")
    start = ["row", "parts", 0]
    changes = [
        (["row", "parts"], [], "row_shape"),
        (start+["correct"], True, "key_domain"),
        (start+["correct"], 6, "key_domain"),
        (start+["points"], 7, "part_points"),
        (start+["choices"], [], "choice_count"),
        (start+["choices", 1, "id"], "0", "choice_id"),
        (start+["choices", 1, "text"], "fixture-０", "choice_display"),
        (start+["choices", 1, "cells"], ["x"], "choice_shape"),
        (start+["lines"], [], "lesson"),
        (["meta","family"], "other", "family"),
        (["meta","day"], "2025-04-01", "legal_flag"),
        (["meta","origin","item"], "not-original", "new_with_source"),
    ]
    for path, value, reason in changes:
        packet = canonical(mutate(obj, path, value))
        yield dict(d, digest=sha(packet)), packet, rules, reason
    yield d, canonical(obj) + b" ", rules, "material_changed"
    yield d, canonical(obj), mutate(rules, ["profile","legal_reference_day"], "2025-04-01"), "legal_day"
    yield dict(d, category="U"), canonical(obj), rules, "origin"
    yield dict(d, subtype="R2b"), canonical(obj), rules, "subtype"
    yield dict(d, group="B"), canonical(obj), rules, "allocation"
