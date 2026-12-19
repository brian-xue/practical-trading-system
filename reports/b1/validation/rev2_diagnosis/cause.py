import sys, json
sys.path.insert(0, "/home/user/practical-trading-system/scripts"); sys.path.insert(0, "/home/user/practical-trading-system/src")
import numpy as np
import b1_run as R
from pts.text import b1_synthetic as bs, b1_features as bf, b1_eval as be, b1_pipeline as bp
start, n = int(sys.argv[1]), int(sys.argv[2])
for seed in range(start, start + n):
    f, dates = bs.b1a_filings(seed)
    sig = bf.monthly_signal(f, dates, "cosine_nostop")
    out = {"seed": seed}
    for isd in (0.0, 0.004, 0.012):
        p = bs.b1a_returns(seed, sig, 0.0, issuer_sd=isd).merge(sig[["date","cik","signal"]].rename(columns={"signal":"sim_rank"}), on=["date","cik"], how="left")
        ic = be.partial_ic(p, "sim_rank", "label", R.SYN_PRICE, R.SYN_FUND)
        t = be.nw_test(ic, 3)
        out[str(isd)] = {"mean": t["mean"], "se": t["se"], "t": t["t"], "tc": bp._issuer_cluster_ic_t(p, "sim_rank", R.SYN_PRICE, R.SYN_FUND, 30)}
    # signal persistence: corr of sim_rank across 12 months within firm
    w = sig.pivot(index="date", columns="cik", values="signal")
    out["sig_ac3"] = float(np.nanmean([w.iloc[i].corr(w.iloc[i+3]) for i in range(len(w)-3)]))
    out["sig_ac12"] = float(np.nanmean([w.iloc[i].corr(w.iloc[i+12]) for i in range(len(w)-12)]))
    print(json.dumps(out), flush=True)
