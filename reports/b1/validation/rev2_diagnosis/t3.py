import sys, json
sys.path.insert(0, "/home/user/practical-trading-system/scripts"); sys.path.insert(0, "/home/user/practical-trading-system/src")
import numpy as np
import b1_run as R
from pts.text import b1_synthetic as bs, b1_features as bf, b1_eval as be
start,n=int(sys.argv[1]),int(sys.argv[2])
for seed in range(start,start+n):
    f, dates = bs.b1a_filings(seed)
    sig = bf.monthly_signal(f, dates, "cosine_nostop")
    p = bs.b1a_returns(seed, sig, 0.0, issuer_sd=0.0).merge(sig[["date","cik","signal"]].rename(columns={"signal":"sim_rank"}), on=["date","cik"], how="left")
    a = be.partial_ic(p,"sim_rank","label",R.SYN_PRICE,R.SYN_FUND).mean()
    q=p.copy(); q["label"]=np.random.default_rng(10**7+seed).normal(size=len(q))
    b = be.partial_ic(q,"sim_rank","label",R.SYN_PRICE,R.SYN_FUND).mean()
    # independent-stream returns
    p2 = bs.b1a_returns(10**6+seed, sig, 0.0, issuer_sd=0.0).merge(sig[["date","cik","signal"]].rename(columns={"signal":"sim_rank"}), on=["date","cik"], how="left")
    c = be.partial_ic(p2,"sim_rank","label",R.SYN_PRICE,R.SYN_FUND).mean()
    print(json.dumps({"seed":seed,"actual":a,"newlabel":b,"farseed":c}),flush=True)
