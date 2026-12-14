"""Offline optional capabilities. Results are mechanical evidence, NEVER admissions."""
from __future__ import annotations
import math,unicodedata
from importlib.metadata import version,PackageNotFoundError
from typing import NamedTuple

class Hold(ValueError): pass
class Evidence(NamedTuple):
    engine:str
    version:str
    result:object
    status:str="mechanical-only"
def need(name,pin):
    try: found=version(name)
    except PackageNotFoundError: raise Hold("dependency-missing:"+name) from None
    if pin is None or found!=pin: raise Hold("dependency-not-pinned:"+name)
    return found

def solve(matrix, rhs, backend, pins):
    """Cross-check small *real* systems, not independent derivation of A/b."""
    if backend not in ("numpy","scipy"):raise Hold("unknown-engine")
    n=len(rhs)
    if not (0<n<=24 and len(matrix)==n and all(len(x)==n for x in matrix)):raise Hold("shape")
    if not all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=1e12 for row in [*matrix,rhs] for x in row):raise Hold("domain")
    need("numpy",pins.get("numpy")); v=need(backend,pins.get(backend))
    import numpy as np
    a=np.array(matrix,dtype=float);b=np.array(rhs,dtype=float)
    if not np.isfinite(np.linalg.cond(a)) or np.linalg.cond(a)>1e9:raise Hold("unsafe-conditioning")
    if backend=="numpy":x=np.linalg.solve(a,b)
    else:
        from scipy.sparse import csc_matrix
        from scipy.sparse.linalg import spsolve
        x=spsolve(csc_matrix(a),b)
    if not np.isfinite(x).all() or not np.allclose(a@x,b,rtol=1e-9,atol=1e-11):raise Hold("residual")
    return Evidence(backend,v,tuple(map(float,x)))

def topology(left,right,pin):
    """Small *passive undirected* multigraph, labels ground/ports, edge types.
    Isomorphism of these graphs is neither equivalence of solutions nor a
    complete family identity; values omitted intentionally. No active circuits.
    """
    v=need("networkx",pin)
    import networkx as nx
    from collections import Counter
    def graph(item):
        roles,edges=item
        if not (1<=len(roles)<=12 and 1<=len(edges)<=20):raise Hold("graph-size")
        if any(type(k) is not str or r not in ("gnd","port","internal") for k,r in roles.items()):raise Hold("node-domain")
        if sum(r=="gnd" for r in roles.values())!=1 or sum(r=="port" for r in roles.values())!=1:raise Hold("port-semantics")
        g=nx.MultiGraph()
        for k,r in roles.items():g.add_node(k,role=r)
        for u,w,c in edges:
            if c not in ("R","L","C") or u==w or u not in roles or w not in roles:raise Hold("edge-domain")
            g.add_edge(u,w,kind=c)
        if not nx.is_connected(g):raise Hold("disconnected")
        return g
    def edges(a,b):return Counter(x["kind"] for x in a.values())==Counter(x["kind"] for x in b.values())
    result=nx.is_isomorphic(graph(left),graph(right),node_match=lambda a,b:a["role"]==b["role"],edge_match=edges)
    return Evidence("networkx",v,result)
def similarity(a,b,pin):
    v=need("rapidfuzz",pin)
    if not all(isinstance(x,str) and 0<len(x)<=4096 for x in (a,b)):raise Hold("text-size")
    from rapidfuzz import fuzz
    # NFC not NFKC: no rewriting mathematical subscripts, units or exponents.
    return Evidence("rapidfuzz",v,float(fuzz.ratio(unicodedata.normalize("NFC",a),unicodedata.normalize("NFC",b))))
def slot_assignment(domains,pin):
    """Small all-different assignment. NOT the D release/approval algorithm."""
    v=need("ortools",pin)
    if not 1<=len(domains)<=24 or any(not 1<=len(d)<=64 or len(set(d))!=len(d) or
        any(type(i) is not int or i<0 or i>=512 for i in d) for d in domains):raise Hold("assignment-domain")
    from ortools.sat.python import cp_model
    m=cp_model.CpModel(); xs=[m.new_int_var_from_domain(cp_model.Domain.from_values(d),f"s{i}") for i,d in enumerate(domains)]
    m.add_all_different(xs); s=cp_model.CpSolver()
    s.parameters.num_search_workers=1;s.parameters.max_time_in_seconds=.5;s.parameters.random_seed=0
    status=s.solve(m)
    if status==cp_model.INFEASIBLE:answer=None
    elif status in (cp_model.FEASIBLE,cp_model.OPTIMAL):answer=tuple(int(s.value(x)) for x in xs)
    else:raise Hold("unknown-or-cutoff")
    if answer and (len(set(answer))!=len(xs) or any(value not in d for value,d in zip(answer,domains))):raise Hold("invalid-witness")
    return Evidence("ortools",v,answer)
def passive_series(resistances,pin):
    """A deliberately narrow Lcapy interface; no user-supplied netlist parser."""
    v=need("lcapy",pin)
    if not 2<=len(resistances)<=8 or any(type(r) is not int or not 1<=r<=10**6 for r in resistances):raise Hold("resistance-domain")
    from lcapy import R
    from functools import reduce
    from operator import add
    z=reduce(add,(R(r) for r in resistances)).Z
    # Lcapy wraps a SymPy quantity. Check units and exact scalar before conversion.
    from sympy.physics.units import ohm
    if z.units != ohm or z.sympy != sum(resistances):raise Hold("series-disagreement")
    return Evidence("lcapy",v,float(z.sympy))
