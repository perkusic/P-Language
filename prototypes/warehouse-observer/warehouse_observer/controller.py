"""Deterministic stepping controller; logical guards, not separate processes.

This is a new executable prototype, not a translation/proof of the students' P
model. Each robot has one task; bays have one reserved slot each.
"""
from dataclasses import dataclass, field
from .geometry import (STATIONS, ZONE_CENTRES, BAY_Y, HUMAN_SIZE, advance,
                       zones_at, bays_at)


@dataclass
class Robot:
    rid: int
    priority: int
    due: int
    route: list
    pos: int = -1
    zone: int | None = None
    bay: int | None = None
    held: set = field(default_factory=set)
    target: tuple | None = None
    target_kind: str = ""
    target_zone: int | None = None
    pending: int | None = None
    req: int = 0
    preempt: int | None = None
    state: str = "delivering"
    cooldown_until: float = 0
    sanctioned: bool = False
    excused: bool = False
    delivered: bool = False
    infractions: int = 0
    causes: set = field(default_factory=set)


class Simulation:
    def __init__(self, backend, log, policy="baseline", human_at=6.0,
                 human_stay=4.0, deadlines=(13, 25), speed=1.0, unsafe_human=False):
        if policy not in ("baseline", "suspend", "excuse"):
            raise ValueError("Unknown policy")
        self.backend, self.log, self.policy = backend, log, policy
        self.human_at, self.human_stay, self.speed = human_at, human_stay, speed
        self.unsafe_human = unsafe_human
        self.robots = {1: Robot(1, 4, deadlines[0], [0, 1, 2]),
                       2: Robot(2, 8, deadlines[1], [2, 1, 0])}
        self.owners = {z: None for z in range(3)}
        self.bay_owners = {z: None for z in range(3)}
        self.closed = False  # prepare blocks admission before commit
        self.phase = "open"
        self.human_state = "outside"
        self.human_inside = False
        self.human_until = 0.0
        self.adaptation = 0
        self.tick = 0
        self.physical_zones = {rid: set() for rid in self.robots}
        self.physical_bays = {rid: set() for rid in self.robots}
        self.emit("CONFIG", policy=policy, zones=3, bayCapacity=1,
                  dt=backend.dt, speed=speed, model="kinematic-boxes-v1")
        for r in self.robots.values():
            self.emit("TASK_CREATED", taskId=r.rid, robotId=r.rid,
                      priority=r.priority, assignedTick=0, dueTick=r.due)

    @property
    def time(self):
        return self.backend.time

    def emit(self, event, **payload):
        row = self.log.emit(self.time, event, **payload)
        self.backend.display_event(event, payload)
        return row

    def delay(self, r, cause, zone):
        if r.state == "delivering" and not r.excused:
            r.causes.add(cause)
        self.emit("DELAY", taskId=r.rid, robotId=r.rid, cause=cause,
                  zone=zone, reqId=r.req)

    def request(self, r, zone):
        r.pending = zone
        r.req += 1
        self.emit("REQUEST", robotId=r.rid, taskId=r.rid, zone=zone,
                  reqId=r.req, priority=r.priority, infractions=r.infractions)
        if self.closed and zone == 1:
            self.delay(r, "CLOSED", zone)
        elif self.owners[zone] is not None:
            self.delay(r, "OCCUPIED", zone)

    def release_clear_reservations(self, r, keep=None):
        actual = zones_at(self.backend.position(r.rid))
        for z in list(r.held):
            if z != keep and z not in actual:
                self.owners[z] = None
                r.held.remove(z)
                self.emit("RELEASE", robotId=r.rid, zone=z)
        if r.preempt not in r.held:
            r.preempt = None

    def begin(self, r, kind, xy, zone=None):
        r.target, r.target_kind, r.target_zone = tuple(xy), kind, zone

    def arrive(self, r):
        kind, z = r.target_kind, r.target_zone
        r.target = None
        if kind == "zone":
            if r.bay is not None:
                self.bay_owners[r.bay] = None
                r.bay = None
            r.zone = z
            self.release_clear_reservations(r, keep=z)
            # A bay return re-enters the current path position.
            if r.pos < 0 or r.route[r.pos] != z:
                r.pos += 1
        elif kind == "bay":
            r.zone = None
            self.release_clear_reservations(r)
        elif kind == "station":
            r.zone = None
            self.release_clear_reservations(r)
            if r.state == "delivering":
                r.delivered = True
                self.emit("DELIVERED", taskId=r.rid, robotId=r.rid)
                r.state = "done"
            elif r.state == "returning":
                self.emit("RETURNED", robotId=r.rid, taskId=r.rid)
                r.state = "done"
            # A deadline can expire on the final segment. Stay in cooldown
            # at that station; robot_decision settles only after it finishes.

    def retreat(self, r):
        if r.zone is None:
            return False
        z = r.zone
        if self.bay_owners[z] not in (None, r.rid):
            return False  # full bay: remain reserved, never teleport/overwrite
        self.bay_owners[z] = r.rid
        r.bay = z
        r.pending = None
        self.begin(r, "bay", (ZONE_CENTRES[z], BAY_Y), z)
        return True

    def clock_step(self, tick):
        self.tick = tick
        self.emit("TICK", tick=tick)
        for r in self.robots.values():
            if r.state != "delivering" or r.delivered or r.sanctioned or r.excused:
                continue
            if self.policy != "baseline" and self.phase != "open":
                r.due += 1
                self.emit("DUE_UPDATED", taskId=r.rid, dueTick=r.due)
            if tick >= r.due:
                self.emit("EXPIRED", taskId=r.rid, robotId=r.rid)
                if self.policy == "excuse" and r.causes.intersection({"CLOSED", "EVACUATED"}):
                    r.excused = True
                    self.emit("EXCUSED", taskId=r.rid, robotId=r.rid)
                else:
                    r.sanctioned = True
                    r.infractions += 1
                    r.pending = None
                    r.cooldown_until = self.time + 2
                    r.state = "cooldown"
                    self.emit("SANCTION", taskId=r.rid, robotId=r.rid,
                              infractions=r.infractions, cooldown=2)
                    self.emit("ABANDON", taskId=r.rid, robotId=r.rid)

    def adaptation_step(self):
        if self.human_state == "outside" and self.time >= self.human_at:
            self.adaptation += 1
            self.phase, self.closed = "preparing", True
            self.human_state = "waiting"
            self.emit("ADAPT_START", adaptationId=self.adaptation, tick=self.tick)
            self.emit("PREPARE", adaptationId=self.adaptation, zone=1)
            for z in (0, 2):
                self.emit("ACK", adaptationId=self.adaptation, zone=z)
            for r in self.robots.values():
                if r.pending == 1:
                    self.delay(r, "CLOSED", 1)
            if self.unsafe_human:
                self.human_state = "entering"
                self.emit("HUMAN_AUTHORIZED", unsafe=True)
        if self.phase == "preparing":
            owner = self.owners[1]
            if owner is not None:
                r = self.robots[owner]
                if r.preempt != 1:
                    r.preempt = 1
                    self.delay(r, "EVACUATED", 1)
                    self.emit("PREEMPT", robotId=owner, zone=1, cause="EVACUATED")
            if owner is None and not any(1 in zs for zs in self.physical_zones.values()):
                self.emit("ACK", adaptationId=self.adaptation, zone=1)
                self.emit("NORM_COMMITTED", closed=True, adaptationId=self.adaptation)
                self.emit("ADAPT_END", adaptationId=self.adaptation)
                self.phase = "active"
                if self.human_state == "waiting":
                    self.emit("HUMAN_AUTHORIZED", unsafe=False)
                    self.human_state = "entering"

    def human_step(self):
        if self.human_state in ("entering", "leaving"):
            target = (2.0, 0.0) if self.human_state == "entering" else (2.0, 2.0)
            xy = advance(self.backend.position("human"), target, self.speed * self.backend.dt)
            self.backend.set_position("human", xy)
            if xy == target:
                if self.human_state == "entering":
                    self.human_state = "working"
                    self.human_until = self.time + self.human_stay
                else:
                    self.human_state = "gone"
                    self.adaptation += 1
                    self.emit("ADAPT_START", adaptationId=self.adaptation, tick=self.tick)
                    self.closed = False
                    self.emit("NORM_COMMITTED", closed=False, adaptationId=self.adaptation)
                    self.emit("ADAPT_END", adaptationId=self.adaptation)
                    self.phase = "open"
        elif self.human_state == "working" and self.time >= self.human_until:
            self.human_state = "leaving"

    def robot_decision(self, r):
        if r.state == "done" or r.target is not None:
            return
        if r.state == "cooldown":
            if r.zone is not None:
                self.retreat(r)
                return
            if self.time < r.cooldown_until:
                return
            r.state, r.priority = "returning", 0
            if r.bay is None:
                r.state = "done"  # sanctioned before entering the corridor
                self.emit("RETURNED", robotId=r.rid, taskId=r.rid)
                return
            z = r.bay
            r.route = list(range(z, -1, -1)) if r.rid == 1 else list(range(z, 3))
            r.pos = 0
        if r.preempt is not None and r.zone == r.preempt:
            if self.retreat(r):
                return
            return  # stay until a real bay slot becomes available
        if r.pending is not None:
            return
        if r.bay is not None:
            self.request(r, r.bay)
        elif r.pos == len(r.route) - 1:
            station = STATIONS[r.rid] if r.state == "returning" else STATIONS[3 - r.rid]
            self.begin(r, "station", station)
        else:
            self.request(r, r.route[r.pos + 1])

    @staticmethod
    def rank(r):
        return (-r.priority, r.infractions, r.rid)

    def guard_decisions(self):
        for z in range(3):
            if z == 1 and self.closed:
                continue
            requests = [r for r in self.robots.values() if r.pending == z and r.target is None]
            if not requests:
                continue
            best = min(requests, key=self.rank)
            owner = self.owners[z]
            if owner is None:
                self.owners[z] = best.rid
                best.held.add(z)
                best.pending = None
                self.emit("GRANT", robotId=best.rid, taskId=best.rid, zone=z,
                          reqId=best.req, priority=best.priority)
                self.begin(best, "zone", (ZONE_CENTRES[z], 0), z)
            elif owner != best.rid:
                holder = self.robots[owner]
                if self.rank(best) < self.rank(holder) and holder.preempt != z:
                    holder.preempt = z
                    self.delay(holder, "OUTRANKED", z)
                    self.emit("PREEMPT", robotId=owner, zone=z, cause="OUTRANKED")

    def record_occupancy(self):
        for r in self.robots.values():
            zs, bs = zones_at(self.backend.position(r.rid)), bays_at(self.backend.position(r.rid))
            for z in sorted(self.physical_zones[r.rid] - zs):
                self.emit("ZONE_LEFT", robotId=r.rid, zone=z)
            for z in sorted(zs - self.physical_zones[r.rid]):
                self.emit("ZONE_ENTERED", robotId=r.rid, zone=z)
            for z in sorted(self.physical_bays[r.rid] - bs):
                self.emit("BAY_LEFT", robotId=r.rid, zone=z)
            for z in sorted(bs - self.physical_bays[r.rid]):
                self.emit("BAY_ENTERED", robotId=r.rid, zone=z)
            self.physical_zones[r.rid], self.physical_bays[r.rid] = zs, bs
        inside = 1 in zones_at(self.backend.position("human"), HUMAN_SIZE)
        if inside != self.human_inside:
            self.emit("HUMAN_ENTERED" if inside else "HUMAN_LEFT", zone=1)
            self.human_inside = inside

    def run(self, seconds=60):
        complete = False
        try:
            while self.time < seconds:
                new_tick = int(self.time + 1e-7)
                if new_tick > self.tick:
                    self.clock_step(new_tick)
                self.adaptation_step()
                for r in self.robots.values():
                    self.robot_decision(r)
                self.guard_decisions()
                for r in self.robots.values():
                    if r.target is not None:
                        xy = advance(self.backend.position(r.rid), r.target, self.speed * self.backend.dt)
                        self.backend.set_position(r.rid, xy)
                self.human_step()
                self.backend.step()
                self.record_occupancy()
                for r in self.robots.values():
                    if r.target is not None:
                        xy = self.backend.position(r.rid)
                        if abs(xy[0] - r.target[0]) + abs(xy[1] - r.target[1]) < 1e-6:
                            self.arrive(r)
                if all(r.state == "done" for r in self.robots.values()) and self.human_state == "gone":
                    complete = True
                    break
            self.emit("RUN_END", complete=complete,
                      unsettled=[r.rid for r in self.robots.values() if r.state != "done"])
        finally:
            self.backend.close()
            self.log.close()
        return complete
