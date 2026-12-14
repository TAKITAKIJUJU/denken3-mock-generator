"""Offline non-authorizing fixtures. No public netlist/expression inputs; no exam material."""
import json, platform, sys
from importlib import metadata
class Failure(AssertionError): pass
def check(condition, reason):
    if not condition: raise Failure(reason)
def cp_contract(status):
    mapping = {'OPTIMAL':('PASS',True,True),'FEASIBLE':('PASS',True,False),'INFEASIBLE':('FAIL',False,False),'UNKNOWN':('HOLD',False,False),'MODEL_INVALID':('ERROR',False,False)}
    if status not in mapping: return {'status':'UNSUPPORTED','mayReadSolution':False,'provesOptimum':False,'mayApprove':False}
    out,sol,opt=mapping[status]
    return {'status':out,'mayReadSolution':sol,'provesOptimum':opt,'mayApprove':False}
def cp_cases():
    from ortools.sat.python import cp_model
    cases={}
    class First(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self): self.stop_search()
    for label in ('OPTIMAL','FEASIBLE','INFEASIBLE','UNKNOWN','MODEL_INVALID'):
        m=cp_model.CpModel();nums=list(range(1,25)); xx=[m.new_bool_var(f'x{i}') for i in nums]
        m.add(sum(xx)==3);m.add(sum(xx[:12])==2)
        m.maximize(sum(i*x for i,x in zip(nums,xx)))
        m.add_decision_strategy(xx,cp_model.CHOOSE_FIRST,cp_model.SELECT_MAX_VALUE)
        if label=='INFEASIBLE':m.add(sum(xx)==4)
        if label=='MODEL_INVALID':m.add_hint(xx[0],1);m.add_hint(xx[0],0)
        sov=cp_model.CpSolver();p=sov.parameters;p.num_search_workers=1;p.random_seed=11;p.max_time_in_seconds=5;p.cp_model_presolve=False;p.search_branching=cp_model.FIXED_SEARCH
        if label=='UNKNOWN':p.max_time_in_seconds=0.0
        raw=sov.solve(m,First() if label=='FEASIBLE' else None)
        status=sov.status_name(raw)
        check(status==label, ('unexpected CP status',label,status))
        result=cp_contract(status)
        if result['mayReadSolution']:
            vs=[sov.value(x) for x in xx]
            check(sum(vs)==3 and sum(vs[:12])==2,'fixture constraints')
            val=sum(i*x for i,x in zip(nums,vs))
            check(val==sov.objective_value and val<=sov.best_objective_bound,'maximization bounds')
            if result['provesOptimum']:check(val==11+12+24==sov.best_objective_bound,'oracle')
            else:check(val<sov.best_objective_bound,'fixture must actually have nonzero gap')
            result.update(objective=val,upperBound=sov.best_objective_bound)
        cases[label]=result
    check(cp_contract('unexpected')['status']=='UNSUPPORTED','unknown enum')
    return cases
def rlc_cases():
    import sympy as sp
    from lcapy import Circuit,t,s
    from sympy.physics.units import volt,ampere
    # Passive reference orientation: branch voltage from first node to second, same passive-current reference.
    # Fixtures are fixed author-owned constants; only validated typed IR should ever reach an actual solver.
    def build(lines):
        c=Circuit()
        for line in lines:c.add(line)
        return c
    ts=t.sympy; ss=s.sympy
    def equal(a,b):
        check(sp.simplify(a-b)==0,'symbolic equality')
    def vi(q,unit,b):
        check(q.units==unit,('unit mismatch',str(q.units),str(unit)));equal(q.sympy,b)
    dc=build(['V1 1 0 6','R1 1 0 3']); vi(dc.R1.v,volt,6);vi(dc.R1.i,ampere,2)
    # DC component referenced in the reversed orientation.
    rev=build(['V1 1 0 6','R1 0 1 3']);vi(rev.R1.v,volt,-6);vi(rev.R1.i,ampere,-2)
    rc=build(['V1 1 0 step 1','R1 1 2 2','C1 2 0 1 0'])
    rl=build(['V1 1 0 step 1','R1 1 2 2','L1 2 0 1 0'])
    # C voltage [V], L current [A], t>0. Test the causal transient, endpoint limits & scale.
    for q,unit,rhs in [(rc.C1.v,volt,1-sp.exp(-ts/2)),(rl.L1.i,ampere,(1-sp.exp(-2*ts))/2)]:
        check(q.units==unit,'time unit')
        positive=sp.Symbol('tau',positive=True)
        equal(q.sympy.subs(ts,positive),rhs.subs(ts,positive))
        equal(sp.limit(q.sympy,ts,0,dir='+'),0)
    rlc=build(['V1 1 0 step 1','R1 1 2 2','L1 2 3 1 0','C1 3 0 1 0'])
    # Input is unit step. Capacitor voltage interval is solved from a complete RLC netlist.
    rlc_v=rlc.C1.v;check(rlc_v.units==volt,'RLC voltage unit')
    equal(rlc.C1.V(s).sympy,1/(ss*(ss+1)**2))
    equal(sp.limit(rlc_v.sympy,ts,sp.oo),1)
    return {x: {'status':'PASS','mayApprove':False} for x in ('resistive-polarity','reverse-reference','RC-step','RL-step','RLC-Laplace-and-final-value')}
def main():
    versions={k:metadata.version(k) for k in ('lcapy','ortools','numpy','scipy','networkx','rapidfuzz')}
    check(versions=={'lcapy':'1.26','ortools':'9.14.6206','numpy':'2.3.5','scipy':'1.17.0','networkx':'3.4.2','rapidfuzz':'3.14.3'},'backend pins')
    import numpy, scipy.linalg, networkx as nx, rapidfuzz.fuzz
    check(numpy.allclose(scipy.linalg.solve([[2.]], [4.]), [2.]),'scipy-numpy')
    check(nx.is_tree(nx.path_graph(3)) and rapidfuzz.fuzz.ratio('abc','abc')==100,'networkx-rapidfuzz')
    print(json.dumps(dict(python=sys.version.split()[0],platform=platform.platform(),versions=versions,coexistence='PASS',circuits=rlc_cases(),selection=cp_cases(),scope='synthetic mechanics only; no approval; not independent proof'),indent=2))
if __name__=='__main__':main()
