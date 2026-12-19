import sys
sys.path.insert(0, "/home/user/practical-trading-system/scripts"); sys.path.insert(0, "/home/user/practical-trading-system/src")
import numpy as np, pandas as pd
import b1_run as R
from pts.text import b1_synthetic as bs, b1_features as bf, b1_eval as be
seed=1101
f, dates = bs.b1a_filings(seed)
sig = bf.monthly_signal(f, dates, "cosine_nostop")
print("dup date-cik rows in sig:", sig.duplicated(["date","cik"]).sum(), "rows", len(sig), "dates", sig.date.nunique())
p = bs.b1a_returns(seed, sig, 0.0, issuer_sd=0.0).merge(sig[["date","cik","signal"]].rename(columns={"signal":"sim_rank"}), on=["date","cik"], how="left")
print("dup in panel:", p.duplicated(["date","cik"]).sum(), "signal==sim_rank corr", p[["signal","sim_rank"]].corr().iloc[0,1])
print(p.groupby("date").size().describe()[["min","max"]].tolist())
rng=np.random.default_rng(5); ms=[]
for k in range(300):
    q=p.copy(); q["label"]=rng.normal(size=len(q))
    ms.append(be.partial_ic(q,"sim_rank","label",R.SYN_PRICE,R.SYN_FUND).mean())
print("redraw-label sd(mean IC)", np.std(ms))
ic=be.partial_ic(p,"sim_rank","label",R.SYN_PRICE,R.SYN_FUND); print("months",len(ic),"sd IC_t",ic.std(),"sd/sqrt(T)",ic.std()/np.sqrt(len(ic)))
# signal per-firm summary: is sim_rank persistent per firm (e.g. rank depends on firm schedule)?
w=sig.pivot(index="date",columns="cik",values="signal")
fm=w.mean(); print("sd of firm-mean signal",fm.std(),"expected if iid ~", w.stack().std()/np.sqrt(w.notna().sum().mean()))
