"""Frozen local evaluator. Compute all targets independently of dispatch and meter."""
import json, runpy, itertools, random, time, copy, sys
from pathlib import Path

out = Path("result.json")
def save(obj):
    out.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding="utf-8")
def demand_cost(c, peak):
    return peak*(c["demand"]//250)
def assess(c, a):
    if type(a) is not list or len(a)!=len(c["load"]):
        raise ValueError("bad action vector")
    s=c["start"]
    bill=0
    grid=[]
    stock=[]
    for t,x in enumerate(a):
        if type(x) is not int or abs(x)>c["limit"]:
            raise ValueError(f"invalid action at {t}")
        s+=x
        g=c["load"][t]+(1000*x if x>0 else 900*x)
        if not c["reserve"][t]<=s<=c["cap"] or not 0<=g<=c["grid_max"]:
            raise ValueError(f"infeasible at {t}: {s=} {g=}")
        grid.append(g)
        stock.append(s)
        bill+=c["price"][t]*g+abs(x)*c["wear"]
    if s!=c["end"]:
        raise ValueError("end inventory mismatch")
    return bill+demand_cost(c,max(grid)), grid, stock
def brute(c):
    best=None
    for a in itertools.product(range(-c["limit"],c["limit"]+1),repeat=len(c["load"])):
        if sum(a)!=c["end"]-c["start"]: continue
        try: cost=assess(c,list(a))[0]
        except ValueError:continue
        best=cost if best is None else min(best,cost)
    return best
def small():
    rng=random.Random(6351)
    for k in range(40):
        n=rng.randint(2,6)
        cap=rng.randint(2,6)
        yield dict(load=[rng.randrange(0,13)*300 for _ in range(n)], price=[rng.choice([140,640,1260]) for _ in range(n)],
                   reserve=[rng.randint(0,1) for _ in range(n)],cap=cap,start=rng.randint(0,cap),end=rng.randint(0,cap),
                   limit=rng.choice([1,2]),grid_max=rng.choice([2900,4800]),wear=rng.choice([0,27000]),
                   demand=rng.choice([0,650000,3000000]))
def trial():
    start=time.perf_counter()
    solve=runpy.run_path("dispatch.py")["solve"]
    c=json.loads(Path("week.json").read_text("utf-8"))
    ans=solve(copy.deepcopy(c))
    failures=[]
    try:
        actual,grid,stock=assess(c,ans["steps"])
        if type(ans["cost_micro"]) is not int or actual!=ans["cost_micro"]:
            failures.append(f"week cost mismatch reported={ans['cost_micro']} independently priced={actual}, peak={max(grid)/250} kW")
    except (TypeError,KeyError,ValueError) as e:
        failures.append("week "+str(e))
    meter=runpy.run_path("meter.py")
    for x in [-5,-1,0,2,5]:
        got=meter["grid_wh"](8000,x)
        target=8000+max(900*x,1000*x)
        if got!=target:failures.append(f"meter.grid_wh(8000,{x}) returned {got}, expected {target}")
    for w in [0,250,7250]:
        if abs(meter["peak_kw"](w)-w/250)>1e-10:
            failures.append(f"meter.peak_kw({w}) returned {meter['peak_kw'](w)}, expected {w/250}")
    feasible=wrong=0
    for i,case in enumerate(small()):
        target=brute(case)
        feasible+=int(target is not None)
        obj=solve(copy.deepcopy(case))
        try:
            if target is None:
                if obj is not None:raise ValueError("expected infeasible")
            else:
                value=assess(case,obj["steps"])[0]
                if value!=target or type(obj["cost_micro"]) is not int or obj["cost_micro"]!=value:
                    raise ValueError(f"optimum={target}, observed={value}, reported={obj['cost_micro']}")
        except (KeyError,ValueError,TypeError) as e:
            wrong+=1
            if wrong<=2:failures.append(f"small {i}: {e}, input={case}")
    baseline=assess(c,[0]*len(c["load"]))[0]
    stats=dict(cases=40,feasible=feasible,wrong=wrong,seconds=round(time.perf_counter()-start,4))
    if failures:
        save(dict(status="failed",errors=failures,**stats))
        print("FAIL",stats,*failures,sep="\n")
        return 7
    if actual>=baseline:raise ValueError("no improvement over idle")
    summary=dict(status="passed",cost_micro=actual,idle_micro=baseline,peak_kw=max(grid)/250,idle_peak_kw=max(c["load"])/250,**stats)
    save(dict(**summary,steps=ans["steps"],grid_wh=grid,stock=stock))
    print(json.dumps(summary))
    return 0
if __name__=="__main__":
    try:sys.exit(trial())
    except Exception as exc:
        save(dict(status="exception",reason=str(exc)[:400]))
        raise
