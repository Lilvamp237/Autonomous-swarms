"""
runner.py
Run a single simulation from the command line.

Examples:
    # headless, reproducible run
    python runner.py --controller svo-prosocial --demand high --seed 3

    # watch it in sumo-gui with the Neo4j memory (for demos / the graph figure)
    python runner.py --controller svo-mixed --gui --memory neo4j

For many runs (seeds x controllers x demands) use scripts/run_experiments.py.
"""

import argparse
import json

from src.simulation.experiment import CONTROLLERS, ExperimentConfig, run_experiment


def main():
    defaults = ExperimentConfig()
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--controller", choices=CONTROLLERS, default=defaults.controller)
    p.add_argument("--demand", default=defaults.demand, help="low / medium / high (data/routes/demand_<x>.rou.xml)")
    p.add_argument("--seed", type=int, default=defaults.seed)
    p.add_argument("--step-length", type=float, default=defaults.step_length)
    p.add_argument("--duration", type=float, default=defaults.duration)
    p.add_argument("--sensor-radius", type=float, default=defaults.sensor_radius)
    p.add_argument("--memory", choices=["inmemory", "neo4j", "off"], default=defaults.memory)
    p.add_argument("--time-to-teleport", type=float, default=defaults.time_to_teleport)
    p.add_argument("--route-file", default="")
    p.add_argument("--out-dir", default=defaults.out_dir)
    p.add_argument("--gui", action="store_true")
    p.add_argument("--no-irl", action="store_true", help="ablation: no IRL estimate of others' phi")
    p.add_argument("--no-coordinator", action="store_true", help="ablation: no swarm coordinator")
    p.add_argument("--oracle-phi", action="store_true", help="agents know others' true phi")
    a = p.parse_args()

    cfg = ExperimentConfig(
        controller=a.controller, demand=a.demand, seed=a.seed, step_length=a.step_length,
        duration=a.duration, sensor_radius=a.sensor_radius, memory=a.memory,
        time_to_teleport=a.time_to_teleport, gui=a.gui, out_dir=a.out_dir, route_file=a.route_file,
        irl=not a.no_irl, coordinator=not a.no_coordinator, oracle_phi=a.oracle_phi,
    )
    summary = run_experiment(cfg)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
