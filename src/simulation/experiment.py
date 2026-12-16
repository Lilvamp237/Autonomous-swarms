"""
experiment.py
Run ONE reproducible simulation and write its outputs to a run directory.

A run is fully described by an ExperimentConfig (controller, demand level,
seed, step length, duration, ...). The same config always gives the same
result: SUMO gets --seed and every Python random draw uses a seeded RNG.

Outputs in <out_dir>/<run_id>/:
    config.json      the exact configuration used
    ticks.csv        time series, one row per simulated second
    tripinfo.xml     per-vehicle trip statistics from SUMO
    ssm.xml          surrogate safety measures (TTC, DRAC, PET) per conflict
    collisions.xml   every collision SUMO detected
    summary.json     scalar metrics for this run (what the batch runner collects)

Controllers:
    sumo-default    no TraCI control; SUMO's own right-of-way rules at the
                    priority junction (non-SVO baseline)
    svo-selfish     SVO agents, every vehicle phi = 0
    svo-prosocial   SVO agents, every vehicle phi = pi/4
    svo-mixed       SVO agents, phi drawn per vehicle from {0, pi/4, pi/2}
    svo-altruistic  SVO agents, every vehicle phi = pi/2 (shows over-politeness deadlock)

The SVO decision logic itself is in src/simulation/svo_controller.py.
Ablations: irl=False, coordinator=False, memory="off", oracle_phi=True.
"""

import csv
import json
import math
import os
import random
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass

if "SUMO_HOME" in os.environ:
    sys.path.append(os.path.join(os.environ["SUMO_HOME"], "tools"))
import traci  # noqa: E402
import traci.constants as tc  # noqa: E402

from src.agents.inmemory_memory import InMemorySocialMemory  # noqa: E402
from src.agents import svo_agent  # noqa: E402
from src.simulation.svo_controller import SVOIntersectionController  # noqa: E402

svo_agent.VERBOSE = False  # silence per-decision prints during experiments

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# SVO angles are in RADIANS everywhere (svo_agent.compute_utility uses np.cos/np.sin)
PHI_SELFISH = 0.0
PHI_PROSOCIAL = math.pi / 4
PHI_ALTRUISTIC = math.pi / 2

CONTROLLERS = ("sumo-default", "svo-selfish", "svo-prosocial", "svo-mixed", "svo-altruistic")

# Safety thresholds used in summary.json (also written to SUMO's SSM device)
TTC_CRITICAL_S = 1.5
PET_CRITICAL_S = 1.0
DRAC_CRITICAL_MS2 = 3.4


@dataclass
class ExperimentConfig:
    controller: str = "svo-prosocial"
    demand: str = "medium"            # uses data/routes/demand_<demand>.rou.xml
    seed: int = 0
    step_length: float = 0.1          # seconds per simulation step
    duration: float = 900.0           # simulated seconds (fixed horizon)
    sensor_radius: float = 150.0      # metres
    memory: str = "inmemory"          # "inmemory", "neo4j" or "off"
    time_to_teleport: float = -1      # -1 disables teleporting, so gridlock stays visible
    gui: bool = False
    out_dir: str = "results/raw"
    route_file: str = ""              # override; default derived from demand
    # ablation switches (SVO controllers only)
    irl: bool = True                  # estimate others' phi from their trajectories
    coordinator: bool = True          # elect a swarm coordinator on deadlock
    oracle_phi: bool = False          # agents know others' true phi (upper bound)

    @property
    def variant(self):
        parts = []
        if self.memory == "off":
            parts.append("nomem")
        if not self.irl:
            parts.append("noirl")
        if not self.coordinator:
            parts.append("nocoord")
        if self.oracle_phi:
            parts.append("oracle")
        return "+".join(parts) or "full"

    @property
    def run_id(self):
        v = "" if self.variant == "full" or self.controller == "sumo-default" else f"[{self.variant}]"
        return f"{self.controller}{v}__{self.demand}__s{self.seed}"


def _assign_phi(controller, rng):
    if controller == "svo-selfish":
        return PHI_SELFISH
    if controller == "svo-prosocial":
        return PHI_PROSOCIAL
    if controller == "svo-altruistic":
        return PHI_ALTRUISTIC
    if controller == "svo-mixed":
        return rng.choice([PHI_SELFISH, PHI_PROSOCIAL, PHI_ALTRUISTIC])
    raise ValueError(controller)


def _make_memory(kind):
    if kind == "off":
        return None
    if kind == "inmemory":
        return InMemorySocialMemory()
    if kind == "neo4j":
        from src.agents.graph_memory import SocialMemoryEngine
        return SocialMemoryEngine("neo4j://localhost:7687", "neo4j", "Vehicles123")
    raise ValueError(kind)


NET_FILE = os.path.join(PROJECT_ROOT, "data", "networks", "urban_intersection.net.xml")


def _sumo_command(cfg, run_dir, route_file):
    net = NET_FILE
    return [
        "sumo-gui" if cfg.gui else "sumo",
        "-n", net,
        "-r", route_file,
        "--seed", str(cfg.seed),
        "--step-length", str(cfg.step_length),
        "--begin", "0",
        "--end", str(cfg.duration),
        "--time-to-teleport", str(cfg.time_to_teleport),
        "--collision.action", "warn",
        "--collision.check-junctions", "true",
        "--collision-output", os.path.join(run_dir, "collisions.xml"),
        "--tripinfo-output", os.path.join(run_dir, "tripinfo.xml"),
        "--tripinfo-output.write-unfinished", "true",
        "--device.ssm.probability", "1",
        "--device.ssm.measures", "TTC DRAC PET",
        "--device.ssm.thresholds", f"{TTC_CRITICAL_S * 2} {DRAC_CRITICAL_MS2} {PET_CRITICAL_S * 2}",
        "--device.ssm.file", os.path.join(run_dir, "ssm.xml"),
        "--no-step-log", "true",
        "--no-warnings", "true",
        "--duration-log.disable", "true",
    ] + (["--start", "--quit-on-end"] if cfg.gui else [])


# --------------------------------------------------------------------------- #
# Output parsing                                                               #
# --------------------------------------------------------------------------- #
def _float(value):
    try:
        f = float(value)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def _parse_tripinfo(path):
    finished, unfinished = [], 0
    if not os.path.exists(path):
        return finished, unfinished
    for _, el in ET.iterparse(path):
        if el.tag == "tripinfo":
            if el.get("arrival") in (None, "-1", "-1.00"):
                unfinished += 1
            else:
                finished.append({k: float(el.get(k)) for k in ("duration", "timeLoss", "waitingTime", "departDelay")})
            el.clear()
    return finished, unfinished


def _parse_ssm(path):
    ttcs, pets, dracs, n = [], [], [], 0
    if not os.path.exists(path):
        return ttcs, pets, dracs, n
    for _, el in ET.iterparse(path):
        if el.tag == "conflict":
            n += 1
            for tag, bucket in (("minTTC", ttcs), ("PET", pets), ("maxDRAC", dracs)):
                child = el.find(tag)
                if child is not None:
                    v = _float(child.get("value"))
                    if v is not None:
                        bucket.append(v)
            el.clear()
    return ttcs, pets, dracs, n


def _count_collisions(path):
    if not os.path.exists(path):
        return 0
    pairs = set()
    for _, el in ET.iterparse(path):
        if el.tag == "collision":
            pairs.add(tuple(sorted((el.get("collider"), el.get("victim")))))
            el.clear()
    return len(pairs)


def _code_version():
    """git commit of the code that produced a run (with '+dirty' if there were local edits)."""
    import subprocess
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT,
                             capture_output=True, text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=PROJECT_ROOT,
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return rev + ("+dirty" if dirty else "") if rev else "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


# --------------------------------------------------------------------------- #
# Main entry point                                                             #
# --------------------------------------------------------------------------- #
def run_experiment(cfg: ExperimentConfig) -> dict:
    if cfg.controller not in CONTROLLERS:
        raise ValueError(f"controller must be one of {CONTROLLERS}")
    route_file = cfg.route_file or os.path.join(
        PROJECT_ROOT, "data", "routes", f"demand_{cfg.demand}.rou.xml")
    if not os.path.exists(route_file):
        raise FileNotFoundError(f"{route_file} (run scripts/generate_routes.py first)")

    run_dir = os.path.join(cfg.out_dir, cfg.run_id)
    os.makedirs(run_dir, exist_ok=True)
    with open(os.path.join(run_dir, "config.json"), "w") as f:
        json.dump({**asdict(cfg), "route_file": route_file, "code_version": _code_version()}, f, indent=2)

    rng = random.Random(cfg.seed)
    controller = None
    if cfg.controller != "sumo-default":
        controller = SVOIntersectionController(
            phi_of=lambda vid: _assign_phi(cfg.controller, rng),
            net_file=NET_FILE, memory=_make_memory(cfg.memory), use_irl=cfg.irl,
            use_coordinator=cfg.coordinator, oracle_phi=cfg.oracle_phi, step_length=cfg.step_length)

    ticks_per_second = max(1, round(1.0 / cfg.step_length))
    tick_rows = []
    arrived_total = 0
    collision_pairs = set()
    teleports = 0
    control_time = 0.0
    wall_start = time.perf_counter()

    traci.start(_sumo_command(cfg, run_dir, route_file), label=cfg.run_id)
    conn = traci.getConnection(cfg.run_id)
    traci.switch(cfg.run_id)
    try:
        step = 0
        while traci.simulation.getTime() < cfg.duration - 1e-9:
            traci.simulationStep()
            step += 1
            vehicle_ids = traci.vehicle.getIDList()

            if controller is not None:
                t0 = time.perf_counter()
                controller.step(vehicle_ids)
                control_time += time.perf_counter() - t0

            arrived_total += traci.simulation.getArrivedNumber()
            teleports += traci.simulation.getStartingTeleportNumber()
            for c in traci.simulation.getCollisions():
                collision_pairs.add(tuple(sorted((c.collider, c.victim))))

            if step % ticks_per_second == 0:
                speeds = [traci.vehicle.getSpeed(v) for v in vehicle_ids]
                tick_rows.append({
                    "time_s": round(traci.simulation.getTime(), 3),
                    "tick": step,
                    "swarm_mode": cfg.controller,
                    "intersection_delay_s": sum(traci.vehicle.getAccumulatedWaitingTime(v) for v in vehicle_ids),
                    "throughput_vehicles": arrived_total,
                    "collisions": len(collision_pairs),
                    "mean_speed_ms": _mean(speeds) or 0.0,
                    "vehicles_in_network": len(vehicle_ids),
                    "halting_vehicles": sum(1 for s in speeds if s < 0.1),
                    "pending_insertion": len(traci.simulation.getPendingVehicles()),
                })
        pending_at_end = len(traci.simulation.getPendingVehicles())
        in_network_at_end = len(traci.vehicle.getIDList())
    finally:
        if controller is not None:
            controller.close()
        conn.close()
    wall = time.perf_counter() - wall_start

    with open(os.path.join(run_dir, "ticks.csv"), "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(tick_rows[0].keys()))
        writer.writeheader()
        writer.writerows(tick_rows)

    trips, unfinished = _parse_tripinfo(os.path.join(run_dir, "tripinfo.xml"))
    ttcs, pets, dracs, n_conflicts = _parse_ssm(os.path.join(run_dir, "ssm.xml"))
    collisions_xml = _count_collisions(os.path.join(run_dir, "collisions.xml"))

    summary = {
        "run_id": cfg.run_id, "controller": cfg.controller, "variant": cfg.variant,
        "demand": cfg.demand, "seed": cfg.seed,
        "step_length": cfg.step_length, "duration_s": cfg.duration,
        # efficiency
        "throughput_vehicles": arrived_total,
        "throughput_vph": arrived_total * 3600.0 / cfg.duration,
        "mean_travel_time_s": _mean([t["duration"] for t in trips]),
        "mean_time_loss_s": _mean([t["timeLoss"] for t in trips]),
        "mean_waiting_time_s": _mean([t["waitingTime"] for t in trips]),
        # delay including time spent waiting to enter the network (queue spill-back)
        "mean_depart_delay_s": _mean([t["departDelay"] for t in trips]),
        "mean_total_delay_s": _mean([t["timeLoss"] + t["departDelay"] for t in trips]),
        "unfinished_vehicles": unfinished,
        "in_network_at_end": in_network_at_end,
        "pending_insertion_at_end": pending_at_end,
        "teleports": teleports,
        # safety
        "collisions": max(len(collision_pairs), collisions_xml),
        "ssm_conflicts": n_conflicts,
        "min_ttc_s": min(ttcs) if ttcs else None,
        "critical_ttc_events": sum(1 for v in ttcs if v < TTC_CRITICAL_S),
        "critical_pet_events": sum(1 for v in pets if v < PET_CRITICAL_S),
        "critical_drac_events": sum(1 for v in dracs if v > DRAC_CRITICAL_MS2),
        # cost
        "wall_time_s": wall,
        "control_time_ms_per_step": 1000.0 * control_time / max(1, step),
    }
    summary.update(controller.summary() if controller else {})
    with open(os.path.join(run_dir, "summary.json"), "w") as f:
        json.dump(summary, f, indent=2)
    return summary
