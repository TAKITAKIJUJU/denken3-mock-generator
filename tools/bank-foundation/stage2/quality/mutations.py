"""F07: non-exam synthetic challenge registry. Run with stage-1 foundation on PYTHONPATH."""
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import platform
from contracts.bank_ir import ContractError, canonical, preflight, sha
from contracts.fault_suite import fixture, mutate

CATEGORIES = ("numeric", "network", "text_diagram", "choice_rounding",
              "key_explanation", "part_dependency", "law_scope", "exception",
              "facts", "review_invalidation")
UNRESOLVED = {"MISSED", "UNIMPLEMENTED", "TIMEOUT", "ERROR", "HOLD", "FALSE_POSITIVE"}
VERSION = "offline-mutations/v1"


@dataclass(frozen=True)
class Case:
    name: str
    category: str
    path: tuple
    value: object
    equivalent: bool = False


class Registry:
    def __init__(self):
        self.cases = {}

    def register(self, case):
        if not isinstance(case, Case) or case.category not in CATEGORIES or not case.name or not case.path:
            raise ValueError("unsupported mutation")
        if case.name in self.cases:
            raise ValueError("duplicate mutation")
        self.cases[case.name] = case


def base():
    descriptor, obj, rules = fixture("law")
    # Deliberately fabricated sidecar, not a legal fact, current law or live exam record.
    obj["meta"]["qa"] = {"quantity":{"coefficient":"2.0","sign":1,"unit":"sample-unit"},
                 "nets":["AA","BB","CC"],"terminals":["AA","BB"],"polarity":1,
                 "phase":["A","B","C"],"probe":"AA","caption":"AA",
                 "labels":["1.0","2.0","3.0","4.0","5.0"],"round":"0.1",
                 "explained_choice":1,"parts":[{"id":"A","needs":[]},{"id":"B","needs":["A"]}],
                 "law":{"applies":["fixture-a"],"unless":["fixture-b"]},
                 "claims":["fixture-a","fixture-b"],"serial":1}
    descriptor["digest"] = sha(canonical(obj))
    return descriptor, obj, rules


def defaults():
    registry = Registry()
    for name, category, path, val in [
        ("sign","numeric",("quantity","sign"),-1),
        ("coefficient","numeric",("quantity","coefficient"),"4.0"),
        ("unit","numeric",("quantity","unit"),"wrong-unit"),
        ("orphan","network",("terminals",0),"XXX"),
        ("polarity","network",("polarity",),-1),
        ("phase","network",("phase",),["A","C","B"]),
        ("probe","network",("probe",),"CC"),
        ("caption","text_diagram",("caption",),"BB"),
        ("collision","choice_rounding",("labels",1),"1.04"),
        ("explanation","key_explanation",("explained_choice",),2),
        ("cycle","part_dependency",("parts",0,"needs"),["B"]),
        ("missing_input","part_dependency",("parts",1,"needs"),["missing"]),
        ("applicability","law_scope",("law","applies"),[]),
        ("exception_removed","exception",("law","unless"),[]),
        ("missing_condition","facts",("claims",),["fixture-a"]),
        ("changed_revision","review_invalidation",("serial",),2)]:
        registry.register(Case(name,category,("meta","qa",)+path,val))
    registry.register(Case("law_date","law_scope",("meta","day"),"2000-01-01"))
    registry.register(Case("lexical","numeric",("meta","qa","quantity","coefficient"),"2.00",True))
    return registry


def structural(desc,obj,rules):
    try:
        preflight(desc,canonical(obj),rules)
    except ContractError as exc:
        # Do not mistake parsing errors or an arbitrary exception for a detector.
        if str(exc) in {"legal_day", "legal_flag", "choice_display", "key_domain"}:
            return True
        return "ERROR"
    return False


def dependency(x):
    prior=set()
    for part in x["parts"]:
        if part["id"] in prior or not set(part["needs"]).issubset(prior):
            return True
        prior.add(part["id"])
    return False


def collision(x):
    visible=[Decimal(v).quantize(Decimal(x["round"]),rounding=ROUND_HALF_UP) for v in x["labels"]]
    return len(set(visible)) != len(visible)


def checks():
    # Each function sees only the field packet it needs, not the gold mutation or operation.
    return {
        "network":lambda o: not set(o["meta"]["qa"]["terminals"]).issubset(o["meta"]["qa"]["nets"]) or
                            o["meta"]["qa"]["probe"] not in o["meta"]["qa"]["nets"],
        "text_diagram":lambda o:o["meta"]["qa"]["probe"]!=o["meta"]["qa"]["caption"],
        "choice_rounding":lambda o:collision(o["meta"]["qa"]),
        "key_explanation":lambda o:o["row"]["parts"][0]["correct"]!=o["meta"]["qa"]["explained_choice"],
        "part_dependency":lambda o:dependency(o["meta"]["qa"]),
    }


def verdict(fn, control, mutant):
    if fn is None:
        return "UNIMPLEMENTED"
    try:
        clean=fn(deepcopy(control))
        if clean is True:
            return "FALSE_POSITIVE"
        if clean is not False:
            return clean if clean in ("TIMEOUT","ERROR","HOLD","UNIMPLEMENTED","N/A") else "ERROR"
        found=fn(deepcopy(mutant))
        if found is True:
            return "DETECTED"
        if found is False:
            return "MISSED"
        if found in ("TIMEOUT","ERROR","HOLD","UNIMPLEMENTED","N/A"):
            return found
        return "ERROR"
    except TimeoutError:
        return "TIMEOUT"
    except Exception:
        return "ERROR"


def run(registry=None, detectors=None):
    registry=defaults() if registry is None else registry
    detectors=checks() if detectors is None else detectors
    d,obj,rules=base()
    if preflight(d,canonical(obj),rules)["status"]!="HOLD":
        raise ValueError("unexpected approval")
    rows=[]
    for c in registry.cases.values():
        changed=mutate(obj,c.path,c.value)
        new=sha(canonical(changed))
        if d["digest"]==new:
            raise ValueError("no change")
        for mode in ("stale","rehash"):
            desc=dict(d,digest=d["digest"] if mode=="stale" else new)
            record={"case":c.name,"category":c.category,"mode":mode,
                    "mutant":new,"descriptor":sha(canonical(desc))}
            if mode=="stale":
                record.update(integrity=verdict(lambda pair:sha(canonical(pair[1]))!=pair[0]["digest"],
                                                (d,obj),(desc,changed)),
                              structure="N/A",semantics="N/A",invalidation="N/A")
            else:
                if sha(canonical(changed))!=desc["digest"]:
                    raise ValueError("hash mode")
                record.update(integrity="N/A",invalidation="N/A",structure="N/A",semantics="N/A")
                if c.equivalent:
                    if c.path!=("meta","qa","quantity","coefficient") or Decimal(c.value)!=Decimal(obj["meta"]["qa"]["quantity"]["coefficient"]):
                        raise ValueError("equivalence proof required")
                    record["semantics"]="EQUIVALENT"
                elif c.category=="review_invalidation":
                    # An unchanged envelope hash is NOT an audit; this fixture has
                    # no signature verifier, therefore never claim revocation.
                    record["invalidation"]=verdict(detectors.get(c.category),obj,changed)
                else:
                    if c.path[:2]!=("meta","qa"):
                        record["structure"]=verdict(lambda pair:structural(pair[0],pair[1],rules),
                                                    (d,obj),(desc,changed))
                    record["semantics"]=verdict(detectors.get(c.category),obj,changed)
            rows.append(record)
    layers=("integrity","structure","semantics","invalidation")
    totals={mode:{k:dict(Counter(row[k] for row in rows if row["mode"]==mode)) for k in layers}
            for mode in ("stale","rehash")}
    quality="HOLD" if not rows or any(r[layer] in UNRESOLVED for r in rows for layer in layers) else "NOT_AUTHORIZED"
    return {"schema":VERSION,"scope":"synthetic offline only","release":"FORBIDDEN","specialist":quality,
            "implementation_sha256":sha(Path(__file__).read_bytes()),"python":platform.python_version(),
            "fixture_sha256":d["digest"],"categories":dict(Counter(c.category for c in registry.cases.values())),
            "totals":totals,"results":rows}


if __name__=="__main__":
    print(json.dumps(run(),sort_keys=True,indent=2))
