"""Independent whole-week MILP bound. Neither imports nor executes delegated source."""
import json, time, hashlib
from pathlib import Path
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

base=Path(__file__).resolve().parent
src=(base/"week.json").read_bytes()
assert hashlib.sha256(src).hexdigest()=="0c3807c3bcae71e6c7bbee1426538fb71e162b1709c0b49362d2dc4e713a2b23"
a=json.loads(src)
n=len(a["load"])
p=np.array(a["price"],dtype=np.int64)
load=np.array(a["load"],dtype=np.int64)
# The minimum load exceeds maximum discharge. With positive prices,
# simultaneous charge/discharge is strictly dominated by cancelling pairs.
assert min(load)>=900*a["limit"] and min(p)>0 and a["wear"]>=0
# Charge, discharge and end stock in cells. Peak in 100 Wh blocks.
cost=np.r_[p+a["wear"]/1000,-0.9*p+a["wear"]/1000,np.zeros(n),a["demand"]*0.4/1000]
lo=np.r_[np.zeros(2*n),a["reserve"],0.]
hi=np.r_[np.full(2*n,a["limit"]),np.full(n,a["cap"]),a["grid_max"]/100]
lo[3*n-1]=hi[3*n-1]=a["end"]
mat=lil_matrix((2*n,3*n+1))
for t in range(n):
    mat[t,t]=-1
    mat[t,n+t]=1
    mat[t,2*n+t]=1
    if t: mat[t,2*n+t-1]=-1
    mat[n+t,t]=10
    mat[n+t,n+t]=-9
    mat[n+t,3*n]=-1
balance=np.r_[a["start"],np.zeros(n-1)]
constraints=LinearConstraint(mat.tocsr(),np.r_[balance,np.full(n,-np.inf)],np.r_[balance,-load/100])
t0=time.perf_counter()
r=milp(cost,integrality=np.ones(3*n+1),bounds=Bounds(lo,hi),constraints=constraints,
       options={"mip_rel_gap":0.0,"time_limit":60})
assert r.success, r.message
v=np.rint(r.x).astype(np.int64)
assert max(abs(v-r.x))<1e-5 and not np.any(v[:n]*v[n:2*n])
s=v[:n]-v[n:2*n]
stock=np.cumsum(s)+a["start"]
grid=load+1000*v[:n]-900*v[n:2*n]
assert np.all(stock==v[2*n:3*n]) and all(stock>=a["reserve"]) and max(stock)<=a["cap"] and stock[-1]==a["end"]
assert min(grid)>=0 and max(grid)<=a["grid_max"] and max(abs(s))<=a["limit"]
micro=int(grid@p+abs(s).sum()*a["wear"]+grid.max()*a["demand"]//250)
fixed=int(load@p)
assert abs(micro-(fixed+1000*r.mip_dual_bound))<0.5
record=dict(solver="SciPy milp / HiGHS",variables=len(cost),rows=mat.shape[0],mip_gap=r.mip_gap,
            optimal_micro=micro,bound_micro=round(fixed+1000*r.mip_dual_bound),peak_kw=max(grid)/250,
            seconds=round(time.perf_counter()-t0,4))
print(record)
(base/"reference.json").write_text(json.dumps(record,indent=2),encoding="utf8")
