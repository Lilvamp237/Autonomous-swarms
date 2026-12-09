"""
inmemory_memory.py
Drop-in, in-process replacement for SocialMemoryEngine (graph_memory.py).

Same interface (log_interaction / get_historical_svo / close) and same
semantics as the Neo4j schema: one directed INTERACTED_WITH edge per
(ego, target) pair holding yield_count, interaction_count, last distance and
last_seen time, and get_historical_svo returns the 10 most recently seen.

Used for batch experiments so that every run starts with an empty memory,
runs are independent of each other and no database server is needed.
Neo4j is still used for demos and for the graph snapshot figure.
"""


class InMemorySocialMemory:
    HISTORY_LIMIT = 10

    def __init__(self):
        self.svo = {}      # vehicle id -> current SVO angle (radians)
        self.edges = {}    # ego id -> {target id -> edge dict}
        self._clock = 0    # monotonically increasing "timestamp"

    def log_interaction(self, data):
        self._clock += 1
        ego, target = data["ego_id"], data["target_id"]
        self.svo[ego] = data.get("ego_svo_angle", 0.0)
        self.svo[target] = data.get("target_svo_angle", 0.0)
        yielded = 1 if data.get("yielded") else 0

        edge = self.edges.setdefault(ego, {}).get(target)
        if edge is None:
            self.edges[ego][target] = {
                "first_seen": self._clock, "last_seen": self._clock,
                "yield_count": yielded, "interaction_count": 1,
                "distance": data.get("distance", 0.0),
            }
        else:
            edge["last_seen"] = self._clock
            edge["distance"] = data.get("distance", 0.0)
            edge["yield_count"] += yielded
            edge["interaction_count"] += 1

    def get_historical_svo(self, ego_id):
        edges = self.edges.get(ego_id, {})
        recent = sorted(edges.items(), key=lambda kv: kv[1]["last_seen"], reverse=True)
        return [
            {"target_id": t, "svo_angle": self.svo.get(t), "yield_count": e["yield_count"],
             "last_distance": e["distance"]}
            for t, e in recent[: self.HISTORY_LIMIT]
        ]

    def yield_stats(self, vehicle_id):
        """(times this vehicle yielded, conflicts it took part in), over its outgoing edges."""
        edges = self.edges.get(vehicle_id, {}).values()
        return sum(e["yield_count"] for e in edges), sum(e["interaction_count"] for e in edges)

    def forget(self, vehicle_id):
        """Drop a vehicle that has left the network (keeps memory bounded)."""
        self.edges.pop(vehicle_id, None)

    def close(self):
        pass
