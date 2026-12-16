"""
svo_controller.py
Decentralised SVO intersection controller (the method described in the paper).

Each simulation step:

1. PERCEPTION. Every vehicle is classified as approaching the junction (on an
   incoming edge), inside it (on an internal ":J0_" lane) or exiting. For an
   approaching vehicle we know its movement (incoming -> outgoing edge), its
   distance to the stop line, its speed and its estimated time of arrival
   (ETA). Only the first vehicle of each approach lane (the "leader") takes
   decisions; followers simply car-follow.

2. CONFLICTS. Two movements conflict only if the junction's own foe matrix
   (from the SUMO network) says they cross or merge. A leader negotiates only
   with leaders of conflicting movements whose junction occupancy intervals
   [arrival, clearance] overlap with its own (plus safety_buffer_s). Vehicles already inside the junction, or too
   close to stop comfortably ("committed"), are hard constraints: a leader
   whose movement conflicts with them yields.

3. SVO GAME. Each conflicting pair (i, j) plays a 2x2 yield/proceed game
   whose payoffs are expected delays in seconds:
       i proceeds, j yields   d_i = 0,               d_j = gap(i before j)
       i yields, j proceeds   d_i = gap(j before i), d_j = 0
       both yield            d_i = d_j = hesitation_s
       both proceed          collision: -collision_penalty for both
   R_self = -d_self and R_others = -(d_other * (1 + queue_other)
   + d_self * queue_self), so "others" includes the vehicles queued behind
   each car. Utility is U = R_self cos(phi) + R_others sin(phi)
   (SVOAgent.compute_utility). Each vehicle solves the game with its own true
   phi and its ESTIMATE of the other's phi (it never sees the true value):
   it enumerates the pure Nash equilibria and picks the one with the highest
   joint utility. The two vehicles' intended actions are then exchanged (V2X
   intent broadcast):
       (P, Y) or (Y, P)  -> resolved, kept until the winner enters the junction
       (P, P)            -> safety tie-break: earlier ETA goes first
       (Y, Y)            -> both hesitate this step and re-negotiate next step

4. SVO ESTIMATION (IRL). Every time a pair negotiates, each vehicle's
   intended action is evidence about its phi. For each candidate angle on a
   grid over [-pi/4, pi/2] the observer re-solves the same game as a vehicle
   with that angle would, and updates a Bayesian posterior assuming
   noisy-rational choices (BayesianSVOEstimator in irl_estimator.py).
   phi_hat(j) is the posterior mean (neutral prior pi/4 before any
   observation), averaged with the social memory term (fraction of completed
   conflicts in which j yielded, scaled to [0, pi/2], weighted by count).

   Fairness: a vehicle stopped for more than max_wait_s reserves the next free
   slot, i.e. no conflicting vehicle is cleared ahead of it.

5. SWARM COORDINATOR. If every leader in the conflict zone has been stopped
   and yielding for deadlock_time_s while the junction is empty (a deadlock,
   e.g. between over-polite agents), the vehicle with the highest phi_hat is
   elected coordinator for at most authority_s seconds. It releases waves of
   mutually non-conflicting approaches (at most wave_max vehicles), ordered
   by queue pressure, until no leader is stuck any more. Authority is
   temporary and local, so there is no permanent central controller.

6. ACTUATION. Vehicles ignore SUMO's built-in junction right-of-way
   (speedMode 55) so the controller alone decides the crossing order. A
   yielding leader is given a comfortable stopping profile
   v = sqrt(2 b (d - margin)); everyone else is left to SUMO's car-following
   model, which still keeps safe distances to the vehicle ahead.

Ablation switches (ExperimentConfig): irl, coordinator, oracle_phi, and
memory="off".
"""

import math
from dataclasses import dataclass, field

import sumolib
import traci
import traci.constants as tc

from src.agents.irl_estimator import BayesianSVOEstimator
from src.agents.svo_agent import SVOAgent

PHI_PRIOR = math.pi / 4
# speedMode bits: 1 safe speed, 2 max accel, 4 max decel, 8 right of way at intersections,
# 16 brake for red lights, 32 DISREGARD right of way inside the intersection.
# 1+2+4+16+32 = 55: keep car-following safety, but the junction crossing order is decided
# only by this controller (vehicles never stop half-way inside the junction).
SPEED_MODE_CONTROLLER_RIGHT_OF_WAY = 55


@dataclass
class ControllerParams:
    clear_length_m: float = 22.0      # path length through the junction incl. vehicle length
    safety_buffer_s: float = 1.0      # minimum time separation between conflicting occupancies
    max_speed: float = 13.89          # m/s (vType maxSpeed)
    hesitation_s: float = 2.0         # delay both suffer if both yield
    collision_penalty: float = 100.0  # payoff (s) if both proceed
    comfort_decel: float = 3.0        # m/s^2 used for yielding stop profile
    max_decel: float = 4.5            # m/s^2 (vType decel); defines "committed"
    accel: float = 2.6                # m/s^2 (vType accel); used for ETA from standstill
    stop_margin_m: float = 1.0
    deadlock_time_s: float = 2.0
    deadlock_zone_m: float = 8.0      # a stopped leader this close to the stop line can be deadlocked
    authority_s: float = 30.0
    max_wait_s: float = 20.0          # starvation guard: after this long stopped, a vehicle reserves the next slot
    wave_max: int = 5
    irl_epsilon: float = 0.1          # noisy-rationality: P(vehicle deviates from its best response)
    irl_observe_every_s: float = 1.0  # at most one observation per vehicle pair per second


class JunctionModel:
    """Movements and their conflicts, read from the SUMO network file."""

    def __init__(self, net_file, junction_id="J0"):
        net = sumolib.net.readNet(net_file, withInternal=True)
        node = net.getNode(junction_id)
        self.internal_prefix = f":{junction_id}_"
        self.lane_length = {}
        link = {}
        for edge in node.getIncoming():
            if edge.getFunction() == "internal":
                continue
            self.lane_length[edge.getID()] = edge.getLanes()[0].getLength()
            for out, conns in edge.getOutgoing().items():
                for c in conns:
                    link[(edge.getID(), out.getID())] = node.getLinkIndex(c)
        self.incoming = set(self.lane_length)
        self.conflicts = {
            a: {b for b in link if b[0] != a[0]
                and (node.areFoes(link[a], link[b]) or node.areFoes(link[b], link[a]))}
            for a in link
        }

    def conflict(self, m1, m2):
        return m1 is not None and m2 is not None and m2 in self.conflicts.get(m1, ())


@dataclass
class VState:
    phase: str            # "approach", "inside" or "exit"
    move: tuple
    dist: float
    speed: float
    waiting: float
    eta: float = 0.0      # time until the front reaches the stop line
    t_out: float = 0.0    # time until the vehicle has cleared the junction
    queue: int = 0
    committed: bool = False


@dataclass
class Stats:
    pair_decisions: int = 0
    intent_conflicts: int = 0     # both wanted to proceed -> tie-break
    hesitations: int = 0          # both yielded this step
    deadlocks: int = 0
    revoked: int = 0              # clearances withdrawn because an ETA drifted
    committed_overlaps: int = 0
    starvation_overrides: int = 0   # steps where two vehicles that cannot stop any more overlap
    forced_entries: int = 0       # vehicles that entered the junction without clearance
    coordinator_elections: int = 0
    waves: int = 0
    phi_abs_error_sum: float = 0.0
    phi_estimates: int = 0
    coordinator_phi_true: list = field(default_factory=list)
    exit_abs_error: list = field(default_factory=list)     # |IRL posterior mean - true phi| at exit
    exit_observations: list = field(default_factory=list)
    irl_observations: int = 0
    exit_pairs: list = field(default_factory=list)          # (true phi deg, estimated phi deg)
    irl_informative: int = 0


class SVOIntersectionController:
    def __init__(self, phi_of, net_file, memory=None, use_irl=True, use_coordinator=True,
                 oracle_phi=False, params=None, step_length=0.1):
        """
        phi_of: callable(vehicle_id) -> true SVO angle (radians) for a new vehicle
        memory: object with log_interaction / yield_stats (InMemorySocialMemory,
                SocialMemoryEngine) or None
        """
        self.p = params or ControllerParams()
        self.jm = JunctionModel(net_file)
        self.phi_of = phi_of
        self.memory = memory
        self.use_irl = use_irl
        self.use_coordinator = use_coordinator
        self.oracle_phi = oracle_phi
        self.dt = step_length
        self.stats = Stats()

        self.agents = {}          # vid -> SVOAgent (holds the true phi)
        self.move = {}            # vid -> (incoming, outgoing)
        self.irl = BayesianSVOEstimator(epsilon=self.p.irl_epsilon)
        self.last_observed = {}   # frozenset pair -> sim time of the last IRL observation
        self.resolved = {}        # frozenset({i, j}) -> (winner, loser)
        self.stopped_for = {}     # candidate vid -> seconds stopped without clearance
        self.cleared = {}         # vid -> time it got clearance to enter (insertion-ordered)
        self.ever_cleared = set()
        self.entered = set()
        self.controlled = set()   # vehicles we currently hold with setSpeed

        self.coordinator = None
        self.authority_until = 0.0
        self.wave = set()

    # ------------------------------------------------------------------ setup
    def _register(self, vid):
        self.agents[vid] = SVOAgent(vid, phi=self.phi_of(vid))
        route = traci.vehicle.getRoute(vid)
        self.move[vid] = next(((route[k], route[k + 1]) for k in range(len(route) - 1)
                               if route[k] in self.jm.incoming), None)
        traci.vehicle.subscribe(vid, [tc.VAR_ROAD_ID, tc.VAR_LANEPOSITION, tc.VAR_SPEED,
                                      tc.VAR_WAITING_TIME])
        traci.vehicle.setSpeedMode(vid, SPEED_MODE_CONTROLLER_RIGHT_OF_WAY)

    def _unregister(self, vid):
        if vid in self.agents and self.irl.observations(vid):
            est = self.irl.mean(vid)
            self.stats.exit_abs_error.append(abs(est - self.agents[vid].phi))
            self.stats.exit_pairs.append((round(math.degrees(self.agents[vid].phi)), math.degrees(est)))
            self.stats.exit_observations.append(self.irl.observations(vid))
        for d in (self.agents, self.move, self.stopped_for):
            d.pop(vid, None)
        self.irl.forget(vid)
        for key in [k for k in self.last_observed if vid in k]:
            del self.last_observed[key]
        self.controlled.discard(vid)
        self.wave.discard(vid)
        self.cleared.pop(vid, None)
        self.ever_cleared.discard(vid)
        self.entered.discard(vid)
        for key in [k for k in self.resolved if vid in k]:
            del self.resolved[key]

    # ------------------------------------------------------------ perception
    def _eta(self, dist, speed):
        """Arrival time at the stop line: constant current speed, or accelerating from
        standstill for (nearly) stopped vehicles. Slowing vehicles therefore look "later",
        which lets them be cleared into a later slot and merge smoothly; if they then speed
        up, _revalidate_clearances takes the clearance back while they can still stop."""
        if dist <= 0:
            return 0.0
        if speed > 1.0:
            return dist / speed
        return math.sqrt(2 * dist / self.p.accel)

    def _traverse(self, length, speed):
        """Time to drive `length` metres starting at `speed` (accelerating, capped at max speed)."""
        if length <= 0:
            return 0.0
        return min(length / max(speed, 0.1),
                   (-speed + math.sqrt(speed * speed + 2 * self.p.accel * length)) / self.p.accel)

    def _overlap(self, a, b):
        """Do the junction occupancy intervals of two vehicles overlap (with safety buffer)?"""
        buf = self.p.safety_buffer_s
        return a.eta < b.t_out + buf and b.eta < a.t_out + buf

    def _perceive(self, vehicle_ids):
        results = traci.vehicle.getAllSubscriptionResults()
        states, queues = {}, {}
        for vid in vehicle_ids:
            r = results.get(vid)
            if not r:
                continue
            road, pos, speed = r[tc.VAR_ROAD_ID], r[tc.VAR_LANEPOSITION], r[tc.VAR_SPEED]
            if road in self.jm.incoming:
                dist = max(0.0, self.jm.lane_length[road] - pos)
                s = VState("approach", self.move[vid], dist, speed, r[tc.VAR_WAITING_TIME])
                s.eta = self._eta(dist, speed)
                v_arrive = min(self.p.max_speed, math.sqrt(speed * speed + 2 * self.p.accel * dist))
                s.t_out = s.eta + self._traverse(self.p.clear_length_m, v_arrive)
                # cannot stop before the junction any more (a stopped vehicle can always stay stopped)
                s.committed = speed > 0.1 and speed * speed / (2 * self.p.max_decel) >= dist - self.p.stop_margin_m
                queues.setdefault(road, []).append(vid)
            elif road.startswith(self.jm.internal_prefix):
                s = VState("inside", self.move[vid], 0.0, speed, r[tc.VAR_WAITING_TIME])
                s.t_out = self._traverse(max(0.0, self.p.clear_length_m - pos), speed)
            else:
                s = VState("exit", self.move[vid], 0.0, speed, r[tc.VAR_WAITING_TIME])
            states[vid] = s
        leaders = []
        for road, vids in queues.items():
            vids.sort(key=lambda v: states[v].dist)
            for k, v in enumerate(vids):
                states[v].queue = len(vids) - 1 - k
            leaders.append(vids[0])
        return states, queues, leaders

    # ------------------------------------------------------- SVO estimation
    def phi_hat(self, vid):
        if self.oracle_phi:
            return self.agents[vid].phi
        # IRL posterior mean (weight 1 + number of observed decisions), else the neutral prior
        n_irl = self.irl.observations(vid) if self.use_irl else 0
        num, den = (self.irl.mean(vid) * (1 + n_irl), 1.0 + n_irl) if n_irl else (PHI_PRIOR, 1.0)
        # social memory: fraction of completed conflicts in which the vehicle yielded
        if self.memory is not None:
            yields, n = self.memory.yield_stats(vid)
            if n:
                num += (yields / n) * (math.pi / 2) * n
                den += n
        est = num / den
        self.stats.phi_abs_error_sum += abs(est - self.agents[vid].phi)
        self.stats.phi_estimates += 1
        return est

    # --------------------------------------------------------------- the game
    def _choose(self, me, other, phi_me, phi_other, s_me, s_o):
        """Action ('P' or 'Y') vehicle `me` intends, from its own point of view."""
        p = self.p
        # extra delay the second vehicle suffers so that it enters only after the first has cleared
        gap_me_first = max(0.0, s_me.t_out + p.safety_buffer_s - s_o.eta)
        gap_o_first = max(0.0, s_o.t_out + p.safety_buffer_s - s_me.eta)
        delays = {("P", "Y"): (0.0, gap_me_first), ("Y", "P"): (gap_o_first, 0.0),
                  ("Y", "Y"): (p.hesitation_s, p.hesitation_s), ("P", "P"): None}
        agent_me, agent_o = self.agents[me], self.agents[other]

        def utilities(outcome):
            d = delays[outcome]
            if d is None:
                return (agent_me.compute_utility(-p.collision_penalty, -p.collision_penalty, phi_me),
                        agent_o.compute_utility(-p.collision_penalty, -p.collision_penalty, phi_other))
            d_me, d_o = d
            u_me = agent_me.compute_utility(-d_me, -(d_o * (1 + s_o.queue) + d_me * s_me.queue), phi_me)
            u_o = agent_o.compute_utility(-d_o, -(d_me * (1 + s_me.queue) + d_o * s_o.queue), phi_other)
            return u_me, u_o

        U = {o: utilities(o) for o in delays}
        flip = {"P": "Y", "Y": "P"}
        nash = [(a, b) for (a, b) in U
                if U[(a, b)][0] >= U[(flip[a], b)][0] and U[(a, b)][1] >= U[(a, flip[b])][1]]
        candidates = nash or [o for o in U if o != ("P", "P")]
        # highest joint utility; ties -> the earlier-arriving vehicle goes first
        first = ("P", "Y") if (s_me.eta, me) <= (s_o.eta, other) else ("Y", "P")
        best = max(candidates, key=lambda o: (round(sum(U[o]), 9), o == first))
        return best[0]

    def _resolve_pair(self, i, j, states):
        key = frozenset((i, j))
        if key in self.resolved:
            return self.resolved[key][0]
        si, sj = states[i], states[j]
        phi_hat_i, phi_hat_j = self.phi_hat(i), self.phi_hat(j)
        a_i = self._choose(i, j, self.agents[i].phi, phi_hat_j, si, sj)
        a_j = self._choose(j, i, self.agents[j].phi, phi_hat_i, sj, si)
        self._observe(i, j, a_i, a_j, phi_hat_i, phi_hat_j, states)
        if a_i == "Y" and a_j == "Y":
            self.stats.hesitations += 1
            return None
        if a_i == a_j == "P":
            self.stats.intent_conflicts += 1
            winner = i if (si.eta, i) <= (sj.eta, j) else j
        else:
            winner = i if a_i == "P" else j
        loser = j if winner == i else i
        self.resolved[key] = (winner, loser)
        self.stats.pair_decisions += 1
        return winner

    def _observe(self, i, j, a_i, a_j, phi_hat_i, phi_hat_j, states):
        """IRL update: each vehicle's broadcast intent is evidence about its phi.
        For every candidate phi, re-solve the game as that vehicle would have
        (it models the other vehicle with the swarm's estimate) and compare."""
        if not self.use_irl or self.oracle_phi:
            return
        t = traci.simulation.getTime()
        key = frozenset((i, j))
        if t - self.last_observed.get(key, -1e9) < self.p.irl_observe_every_s:
            return
        self.last_observed[key] = t
        si, sj = states[i], states[j]
        for me, other, action, phi_hat_other, s_me, s_o in ((i, j, a_i, phi_hat_j, si, sj),
                                                             (j, i, a_j, phi_hat_i, sj, si)):
            predicted = [self._choose(me, other, phi, phi_hat_other, s_me, s_o) for phi in self.irl.grid]
            self.stats.irl_observations += 1
            if len(set(predicted)) > 1:   # only these change the posterior
                self.stats.irl_informative += 1
            self.irl.update(me, predicted, action)

    # ------------------------------------------------------------- clearances
    def _blocked(self, i, states, occupiers):
        """Hard safety constraint: i's occupancy interval overlaps a conflicting occupier."""
        si = states[i]
        return any(k != i and self.jm.conflict(si.move, states[k].move) and self._overlap(si, states[k])
                   for k in occupiers)

    def _revalidate_clearances(self, states, queues):
        """Re-check clearances every step. Vehicles inside the junction and cleared vehicles
        that can no longer stop are fixed; every other cleared vehicle keeps its clearance
        (in the order clearances were given) only if it does not overlap any of them. So
        when ETAs drift, the vehicle that can still stop is the one that gives way."""
        for v in [v for v in self.cleared if v not in states or states[v].phase != "approach"]:
            del self.cleared[v]
        # clearances follow lane order: behind a vehicle without clearance, nobody keeps one
        # (unless it can no longer stop), otherwise it would reserve a slot it cannot use
        for vids in queues.values():
            gap_found = False
            for v in vids:
                if v not in self.cleared:
                    gap_found = True
                elif gap_found and not states[v].committed:
                    del self.cleared[v]
                    self.stats.revoked += 1
        kept = [k for k, s in states.items() if s.phase == "inside"]
        committed = [v for v in self.cleared if states[v].committed]
        for v in committed:
            if self._blocked(v, states, kept):
                self.stats.committed_overlaps += 1   # cannot be resolved by braking any more
            kept.append(v)
        for v in [v for v in self.cleared if not states[v].committed]:
            if self._blocked(v, states, kept):
                del self.cleared[v]
                self.stats.revoked += 1
                continue
            kept.append(v)
        return kept

    def _next_wave(self, leaders, queues, states):
        def pressure(v):
            return (states[v].waiting + 1.0) * (1 + states[v].queue)
        chosen = []
        for v in sorted(leaders, key=pressure, reverse=True):
            if all(not self.jm.conflict(states[v].move, states[c].move) for c in chosen):
                chosen.append(v)
        wave, depth = [], 0
        roads = {states[v].move[0]: queues[states[v].move[0]] for v in chosen}
        while len(wave) < self.p.wave_max and any(depth < len(q) for q in roads.values()):
            for q in roads.values():
                if depth < len(q) and len(wave) < self.p.wave_max:
                    wave.append(q[depth])
            depth += 1
        self.stats.waves += 1
        return set(wave)

    # -------------------------------------------------------------- main step
    def step(self, vehicle_ids):
        t = traci.simulation.getTime()
        present = set(vehicle_ids)
        for vid in vehicle_ids:
            if vid not in self.agents:
                self._register(vid)
        for vid in [v for v in self.agents if v not in present]:
            self._unregister(vid)
            if hasattr(self.memory, "forget"):
                self.memory.forget(vid)

        states, queues, leaders = self._perceive(vehicle_ids)
        for v, s in states.items():
            if s.phase == "inside" and v not in self.entered:
                self.entered.add(v)
                if v not in self.ever_cleared:
                    self.stats.forced_entries += 1
        self._log_completed_resolutions(states)

        occupiers = self._revalidate_clearances(states, queues)

        # candidates: first not-yet-cleared vehicle of each approach lane
        candidates = []
        for vids in queues.values():
            for v in vids:
                if v not in self.cleared:
                    candidates.append(v)
                    break

        # end coordinator authority when it expires, the coordinator has left,
        # or its last wave has passed and nobody is stuck any more
        if self.coordinator is not None:
            wave_left = any(states.get(w) and states[w].phase == "approach" for w in self.wave)
            if t >= self.authority_until or self.coordinator not in states:
                self.coordinator, self.wave = None, set()
            elif not wave_left:
                if not any(self.stopped_for.get(v, 0) > 0 for v in candidates):
                    self.coordinator, self.wave = None, set()
                else:
                    self.wave = self._next_wave(leaders, queues, states)

        # starvation guard first (longest-waiting first), then everyone else by arrival time
        starving = sorted((v for v in candidates if states[v].waiting >= self.p.max_wait_s),
                          key=lambda v: -states[v].waiting)
        others = sorted((v for v in candidates if v not in starving), key=lambda v: (states[v].eta, v))
        for i in starving + others:
            si = states[i]
            if self.coordinator is not None and i not in self.wave:
                continue
            if i in starving:
                if not self._blocked(i, states, occupiers):
                    self.cleared[i] = t
                    self.ever_cleared.add(i)
                    self.stats.starvation_overrides += 1
                occupiers.append(i)   # cleared or not, nothing conflicting may be cleared ahead of it
                continue
            if self._blocked(i, states, occupiers):
                continue
            if self.coordinator is None and not si.committed:
                won_all = True
                for j in candidates:
                    if j == i or j in self.cleared or not self.jm.conflict(si.move, states[j].move):
                        continue
                    if not self._overlap(si, states[j]):
                        continue
                    if self._resolve_pair(i, j, states) != i:
                        won_all = False
                        break
                if not won_all:
                    continue
            self.cleared[i] = t
            self.ever_cleared.add(i)
            occupiers.append(i)

        self._detect_deadlock(candidates, states, t)
        self._actuate(states)

    def _detect_deadlock(self, candidates, states, t):
        for v in list(self.stopped_for):
            if v not in candidates:
                del self.stopped_for[v]
        for v in candidates:
            s = states[v]
            stuck = v not in self.cleared and s.speed < 0.1 and s.dist < self.p.deadlock_zone_m
            self.stopped_for[v] = self.stopped_for.get(v, 0.0) + self.dt if stuck else 0.0
        # the junction is in use only if something is actually moving through or towards it
        busy = any(s.phase == "inside" for s in states.values()) or \
            any(v in self.cleared and s.speed > 0.1 for v, s in states.items() if s.phase == "approach")
        stuck_long = [v for v in candidates if self.stopped_for.get(v, 0) >= self.p.deadlock_time_s]
        if not busy and stuck_long and self.coordinator is None:
            self.stats.deadlocks += 1
            for v in stuck_long:
                self.stopped_for[v] = 0.0
            if self.use_coordinator:
                in_range = [v for v, s in states.items() if s.phase == "approach"]
                self.coordinator = max(in_range, key=lambda v: (self.phi_hat(v), v))
                self.authority_until = t + self.p.authority_s
                self.wave = set()
                self.stats.coordinator_elections += 1
                self.stats.coordinator_phi_true.append(self.agents[self.coordinator].phi)

    def _actuate(self, states):
        """Vehicles without a clearance follow a stopping profile to the stop line."""
        for vid, s in states.items():
            if s.phase == "approach" and vid not in self.cleared:
                v_target = math.sqrt(2 * self.p.comfort_decel * max(0.0, s.dist - self.p.stop_margin_m))
                traci.vehicle.setSpeed(vid, v_target)
                self.controlled.add(vid)
            elif vid in self.controlled:
                traci.vehicle.setSpeed(vid, -1)
                self.controlled.discard(vid)

    # ---------------------------------------------------------------- memory
    def _log_completed_resolutions(self, states):
        """When the winner of a negotiated pair enters the junction, record who yielded to whom."""
        for key, (winner, loser) in list(self.resolved.items()):
            sw = states.get(winner)
            if sw is None or sw.phase == "approach":
                continue
            del self.resolved[key]
            if self.memory is None or loser not in states:
                continue
            phi_w, phi_l = self.phi_hat(winner), self.phi_hat(loser)
            self.memory.log_interaction({"ego_id": loser, "target_id": winner, "yielded": True,
                                         "ego_svo_angle": phi_l, "target_svo_angle": phi_w,
                                         "distance": round(states[loser].dist, 2)})
            self.memory.log_interaction({"ego_id": winner, "target_id": loser, "yielded": False,
                                         "ego_svo_angle": phi_w, "target_svo_angle": phi_l,
                                         "distance": round(states[loser].dist, 2)})

    def summary(self):
        s = self.stats
        return {
            "pair_decisions": s.pair_decisions,
            "intent_conflicts": s.intent_conflicts,
            "hesitations": s.hesitations,
            "deadlocks": s.deadlocks,
            "clearances_revoked": s.revoked,
            "committed_overlaps": s.committed_overlaps,
            "starvation_overrides": s.starvation_overrides,
            "forced_entries": s.forced_entries,
            "coordinator_elections": s.coordinator_elections,
            "waves": s.waves,
            "phi_mae_rad": (s.phi_abs_error_sum / s.phi_estimates) if s.phi_estimates else None,
            "irl_exit_mae_rad": (sum(s.exit_abs_error) / len(s.exit_abs_error)) if s.exit_abs_error else None,
            "irl_exit_mean_estimate_deg_by_true": {
                str(k): round(sum(e for t, e in s.exit_pairs if t == k) / sum(1 for t, _ in s.exit_pairs if t == k), 1)
                for k in sorted({t for t, _ in s.exit_pairs})},
            "irl_informative_share": (s.irl_informative / s.irl_observations) if s.irl_observations else None,
            "irl_mean_observations": (sum(s.exit_observations) / len(s.exit_observations))
            if s.exit_observations else None,
            "coordinator_mean_true_phi": (sum(s.coordinator_phi_true) / len(s.coordinator_phi_true))
            if s.coordinator_phi_true else None,
        }

    def close(self):
        if self.memory is not None:
            self.memory.close()
