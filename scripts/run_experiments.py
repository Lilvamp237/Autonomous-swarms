"""
run_experiments.py
Run the full experiment grid (controllers x demand levels x seeds) in parallel
and collect every run's summary.json into one CSV.

Runs that already have a summary.json are skipped, so an interrupted batch can
simply be restarted.

Examples:
    python scripts/run_experiments.py                       # full default grid
    python scripts/run_experiments.py --seeds 3 --duration 300 --out-dir results/pilot
    python scripts/run_experiments.py --controllers sumo-default svo-prosocial --demands high

Output:
    <out-dir>/raw/<run_id>/...      per-run files (see src/simulation/experiment.py)
    <out-dir>/summary.csv           one row per run
"""

import os

# One BLAS thread per worker: each simulation is single-threaded, and N workers each
# starting a CPU-sized OpenBLAS pool can exhaust memory before any run starts.
for _var in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import argparse  # noqa: E402
import csv  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ProcessPoolExecutor, as_completed  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from src.simulation.experiment import CONTROLLERS, ExperimentConfig, run_experiment  # noqa: E402


def _run(cfg):
    try:
        return cfg.run_id, run_experiment(cfg), None
    except Exception as e:  # keep the batch going; report at the end
        return cfg.run_id, None, repr(e)


def collect(raw_dir, out_csv):
    rows = []
    for run_id in sorted(os.listdir(raw_dir)):
        path = os.path.join(raw_dir, run_id, "summary.json")
        if os.path.exists(path):
            with open(path) as f:
                rows.append(json.load(f))
    if not rows:
        return 0
    fieldnames = list(dict.fromkeys(k for row in rows for k in row))  # union, first-seen order
    with open(out_csv, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--controllers", nargs="+", default=[c for c in CONTROLLERS if c != "svo-altruistic"], choices=CONTROLLERS)
    p.add_argument("--demands", nargs="+", default=["low", "medium", "high"])
    p.add_argument("--seeds", type=int, default=20, help="number of seeds (0..N-1)")
    p.add_argument("--first-seed", type=int, default=0)
    p.add_argument("--duration", type=float, default=900.0)
    p.add_argument("--step-length", type=float, default=0.1)
    p.add_argument("--memory", choices=["inmemory", "off"], default="inmemory")
    p.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    p.add_argument("--out-dir", default="results")
    p.add_argument("--no-irl", action="store_true", help="ablation: no IRL estimate of others' phi")
    p.add_argument("--no-coordinator", action="store_true", help="ablation: no swarm coordinator")
    p.add_argument("--oracle-phi", action="store_true", help="agents know others' true phi")
    p.add_argument("--force", action="store_true", help="re-run even if summary.json exists")
    a = p.parse_args()

    os.chdir(ROOT)
    raw_dir = os.path.join(a.out_dir, "raw")
    configs = []
    for demand in a.demands:
        for controller in a.controllers:
            for seed in range(a.first_seed, a.first_seed + a.seeds):
                cfg = ExperimentConfig(controller=controller, demand=demand, seed=seed,
                                       duration=a.duration, step_length=a.step_length,
                                       memory=a.memory, out_dir=raw_dir, irl=not a.no_irl,
                                       coordinator=not a.no_coordinator, oracle_phi=a.oracle_phi)
                done = os.path.exists(os.path.join(raw_dir, cfg.run_id, "summary.json"))
                if a.force or not done:
                    configs.append(cfg)

    print(f"{len(configs)} runs to do ({a.workers} workers) -> {raw_dir}")
    failures = []
    start = time.time()
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        futures = [pool.submit(_run, cfg) for cfg in configs]
        for i, fut in enumerate(as_completed(futures), 1):
            run_id, summary, err = fut.result()
            if err:
                failures.append((run_id, err))
                print(f"[{i}/{len(configs)}] FAILED {run_id}: {err}")
            else:
                print(f"[{i}/{len(configs)}] {run_id}: throughput={summary['throughput_vehicles']} "
                      f"collisions={summary['collisions']} ({summary['wall_time_s']:.0f}s)")

    n = collect(raw_dir, os.path.join(a.out_dir, "summary.csv"))
    print(f"\n{n} runs in {os.path.join(a.out_dir, 'summary.csv')} | batch took {time.time() - start:.0f}s")
    if failures:
        print(f"{len(failures)} failed runs:")
        for run_id, err in failures:
            print(f"  {run_id}: {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
