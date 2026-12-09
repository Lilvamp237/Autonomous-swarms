"""
generate_routes.py
Generate SUMO route files for the 4-way intersection at several demand levels.

Arrivals are Poisson: each origin-destination flow uses SUMO's
period="exp(lambda)" (exponential inter-arrival times), so the arrival
sequence is drawn from SUMO's RNG and changes with --seed. One route file per
demand level is therefore enough; repeated runs vary only the seed.

Usage:
    python scripts/generate_routes.py                 # default low/medium/high
    python scripts/generate_routes.py --levels low=150 high=700
"""

import argparse
import json
import os

# Incoming edge -> {turn direction: outgoing edge}, read from the connections
# in data/networks/urban_intersection.net.xml (dir="s"/"l"/"r").
MOVEMENTS = {
    "-E0": {"s": "E2", "l": "E1", "r": "E3"},  # from north
    "-E1": {"s": "E3", "l": "E2", "r": "E0"},  # from east
    "-E2": {"s": "E0", "l": "E3", "r": "E1"},  # from south
    "-E3": {"s": "E1", "l": "E0", "r": "E2"},  # from west
}
APPROACH_NAMES = {"-E0": "N", "-E1": "E", "-E2": "S", "-E3": "W"}

# Demand per approach, vehicles per hour
DEFAULT_LEVELS = {"low": 200, "medium": 400, "high": 600}
DEFAULT_TURNS = {"s": 0.70, "l": 0.15, "r": 0.15}


def build_routes(rate_vph, turns, demand_end, approach_weights):
    lines = [
        "<routes>",
        '    <vType id="swarm_car" accel="2.6" decel="4.5" sigma="0.5" '
        'length="5" minGap="2.5" maxSpeed="13.89" color="1,0,0"/>',
    ]
    for inc, outs in MOVEMENTS.items():
        weight = approach_weights.get(APPROACH_NAMES[inc], 1.0)
        for direction, out in outs.items():
            share = turns[direction]
            if share <= 0:
                continue
            veh_per_s = rate_vph * weight * share / 3600.0
            flow_id = f"{APPROACH_NAMES[inc]}_{direction}"
            lines.append(
                f'    <flow id="{flow_id}" type="swarm_car" begin="0" end="{demand_end}" '
                f'from="{inc}" to="{out}" period="exp({veh_per_s:.6f})" '
                f'departLane="best" departSpeed="max"/>'
            )
    lines.append("</routes>")
    return "\n".join(lines) + "\n"


def parse_kv(items, cast=float):
    out = {}
    for item in items or []:
        key, value = item.split("=")
        out[key] = cast(value)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--levels", nargs="*", help="name=veh_per_hour_per_approach, e.g. low=200 high=600")
    p.add_argument("--turns", nargs="*", help="s=0.7 l=0.15 r=0.15")
    p.add_argument("--weights", nargs="*", help="Per-approach multipliers, e.g. N=1.2 S=1.2 E=0.8 W=0.8")
    p.add_argument("--demand-end", type=float, default=600.0, help="Seconds during which vehicles are generated")
    p.add_argument("--out-dir", default="data/routes")
    args = p.parse_args()

    levels = parse_kv(args.levels) or DEFAULT_LEVELS
    turns = {**DEFAULT_TURNS, **parse_kv(args.turns)}
    if abs(sum(turns.values()) - 1.0) > 1e-6:
        p.error(f"turn shares must sum to 1, got {turns}")
    weights = parse_kv(args.weights)

    os.makedirs(args.out_dir, exist_ok=True)
    for name, rate in levels.items():
        path = os.path.join(args.out_dir, f"demand_{name}.rou.xml")
        with open(path, "w") as f:
            f.write(build_routes(rate, turns, args.demand_end, weights))
        print(f"wrote {path}  ({rate:g} veh/h per approach, {4 * rate:g} veh/h total)")

    # Record the parameters next to the route files for the paper's parameter table
    meta = {"levels_veh_per_h_per_approach": levels, "turn_shares": turns,
            "approach_weights": weights, "demand_end_s": args.demand_end,
            "arrival_process": "Poisson (exponential inter-arrival, SUMO period=exp())"}
    with open(os.path.join(args.out_dir, "demand_levels.json"), "w") as f:
        json.dump(meta, f, indent=2)


if __name__ == "__main__":
    main()
