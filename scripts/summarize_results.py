"""
summarize_results.py
Turn <results>/summary.csv into tables for the paper.

For every metric and demand level: mean, standard deviation and 95% confidence
interval over seeds, plus Welch's t-test (and Mann-Whitney U as a
non-parametric check) of each SVO controller against the sumo-default
baseline and against svo-selfish. Ablations are compared with the full
svo-mixed controller.

Usage:
    python scripts/summarize_results.py results/full

Writes <results>/tables/main_results.csv, ablations.csv and report.md.
"""

import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

METRICS = [
    ("throughput_vehicles", "Throughput (veh)", "higher"),
    ("mean_total_delay_s", "Total delay incl. insertion (s)", "lower"),
    ("mean_time_loss_s", "Time loss on road (s)", "lower"),
    ("pending_insertion_at_end", "Vehicles still waiting to enter", "lower"),
    ("collisions", "Collisions", "lower"),
    ("critical_ttc_events", "Critical TTC events (<1.5 s)", "lower"),
    ("critical_pet_events", "Critical PET events (<1.0 s)", "lower"),
    ("critical_drac_events", "Critical DRAC events (>3.4 m/s2)", "lower"),
]
EXTRA = ["deadlocks", "coordinator_elections", "hesitations", "phi_mae_rad", "irl_exit_mae_rad",
         "control_time_ms_per_step"]
DEMANDS = ["low", "medium", "high", "saturated"]


def ci95(x):
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return np.nan
    return stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


def compare(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[~np.isnan(a)], b[~np.isnan(b)]
    if len(a) < 2 or len(b) < 2 or (a.std() == 0 and b.std() == 0):
        return np.nan, np.nan, np.nan
    t_p = stats.ttest_ind(a, b, equal_var=False).pvalue
    u_p = stats.mannwhitneyu(a, b, alternative="two-sided").pvalue
    pooled = np.sqrt((a.var(ddof=1) + b.var(ddof=1)) / 2)
    d = (a.mean() - b.mean()) / pooled if pooled > 0 else np.nan
    return t_p, u_p, d


def main(root):
    df = pd.read_csv(os.path.join(root, "summary.csv"))
    df["variant"] = df.get("variant", "full").fillna("full")
    out_dir = os.path.join(root, "tables")
    os.makedirs(out_dir, exist_ok=True)

    main_df = df[df.variant == "full"]
    rows = []
    for demand in [d for d in DEMANDS if d in set(main_df.demand)]:
        sub = main_df[main_df.demand == demand]
        for controller, g in sub.groupby("controller"):
            for metric, label, _ in METRICS + [(m, m, "") for m in EXTRA]:
                if metric not in g or g[metric].isna().all():
                    continue
                row = {"demand": demand, "controller": controller, "metric": metric, "label": label,
                       "n": int(g[metric].notna().sum()), "mean": g[metric].mean(),
                       "std": g[metric].std(ddof=1), "ci95": ci95(g[metric])}
                for ref in ("sumo-default", "svo-selfish"):
                    if controller != ref and ref in set(sub.controller):
                        t_p, u_p, d = compare(g[metric], sub[sub.controller == ref][metric])
                        key = "default" if ref == "sumo-default" else "selfish"
                        row.update({f"p_welch_vs_{key}": t_p, f"p_mwu_vs_{key}": u_p, f"cohen_d_vs_{key}": d})
                rows.append(row)
    main_tab = pd.DataFrame(rows)
    main_tab.to_csv(os.path.join(out_dir, "main_results.csv"), index=False)

    abl = df[(df.controller == "svo-mixed") & df.demand.isin(["high", "saturated"])]
    abl_rows = []
    for demand, sub in abl.groupby("demand"):
        full = sub[sub.variant == "full"]
        for variant, g in sub.groupby("variant"):
            for metric in ["mean_total_delay_s", "throughput_vehicles", "critical_ttc_events",
                           "deadlocks", "coordinator_elections", "phi_mae_rad"]:
                if metric not in g or g[metric].isna().all():
                    continue
                t_p, u_p, d = compare(g[metric], full[metric]) if variant != "full" else (np.nan,) * 3
                abl_rows.append({"demand": demand, "variant": variant, "metric": metric,
                                 "n": int(g[metric].notna().sum()), "mean": g[metric].mean(),
                                 "ci95": ci95(g[metric]), "p_welch_vs_full": t_p, "p_mwu_vs_full": u_p,
                                 "cohen_d_vs_full": d})
    abl_tab = pd.DataFrame(abl_rows)
    abl_tab.to_csv(os.path.join(out_dir, "ablations.csv"), index=False)

    # Markdown report: mean ± CI per controller, one table per headline metric
    lines = [f"# Results summary ({root})", "",
             f"{len(df)} runs. Values are mean ± 95% CI over seeds. "
             "`*` = Welch p < 0.05 vs sumo-default, `†` = vs svo-selfish.", ""]
    for metric, label, better in METRICS:
        t = main_tab[main_tab.metric == metric]
        if t.empty:
            continue
        lines += [f"## {label} ({better} is better)", "",
                  "| controller | " + " | ".join(d for d in DEMANDS if d in set(t.demand)) + " |",
                  "|---|" + "---|" * len(set(t.demand))]
        for controller in sorted(set(t.controller)):
            cells = []
            for demand in [d for d in DEMANDS if d in set(t.demand)]:
                r = t[(t.controller == controller) & (t.demand == demand)]
                if r.empty:
                    cells.append("")
                    continue
                r = r.iloc[0]
                mark = ("*" if r.get("p_welch_vs_default", 1) < 0.05 else "") + \
                       ("†" if r.get("p_welch_vs_selfish", 1) < 0.05 else "")
                cells.append(f"{r['mean']:.1f} ± {r['ci95']:.1f}{mark}")
            lines.append(f"| {controller} | " + " | ".join(cells) + " |")
        lines.append("")
    if not abl_tab.empty:
        lines += ["## Ablations (svo-mixed)", "", "| demand | variant | metric | mean ± CI | p vs full |",
                  "|---|---|---|---|---|"]
        for _, r in abl_tab.iterrows():
            p = "" if pd.isna(r.p_welch_vs_full) else f"{r.p_welch_vs_full:.3f}"
            lines.append(f"| {r.demand} | {r.variant} | {r.metric} | {r['mean']:.2f} ± {r.ci95:.2f} | {p} |")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {out_dir}/main_results.csv, ablations.csv, report.md")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results/full")
