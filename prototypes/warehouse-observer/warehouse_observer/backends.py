"""Interchangeable kinematic backends and a visible CoppeliaSim teaching scene."""
import time
from .geometry import STATIONS


class HeadlessBackend:
    def __init__(self, dt=0.05):
        self.dt, self.time = dt, 0.0
        self.positions = {1: STATIONS[1], 2: STATIONS[2], "human": (2.0, 2.0)}

    def position(self, entity):
        return self.positions[entity]

    def set_position(self, entity, xy):
        self.positions[entity] = tuple(xy)

    def step(self):
        self.time = round(self.time + self.dt, 9)

    def close(self):
        pass

    def display_event(self, event, payload):
        pass


class CoppeliaBackend:
    ROOT = "/WarehouseObserverPrototype"

    def __init__(self, host="localhost", port=23000, playback_speed=1, intro_seconds=3, start=True):
        from coppeliasim_zmqremoteapi_client import RemoteAPIClient
        import zmq
        self.client = RemoteAPIClient(host=host, port=port)
        self.client.socket.setsockopt(zmq.RCVTIMEO, 15000)
        self.client.socket.setsockopt(zmq.SNDTIMEO, 15000)
        self.client.socket.setsockopt(zmq.LINGER, 0)
        # Version 2 clients use getObject; newer clients also expose require.
        try:
            self.sim = self.client.getObject("sim")
        except zmq.error.Again as exc:
            raise RuntimeError("The CoppeliaSim TCP port is open, but its ZeroMQ API did not respond. "
                               "Restart its ZMQ remote API server add-on or restart CoppeliaSim, then try again.") from exc
        sim = self.sim
        if sim.getSimulationState() != sim.simulation_stopped:
            raise RuntimeError("Stop the current CoppeliaSim simulation before starting this prototype.")
        from .scene import WarehouseScene, SURFACE
        self.surface = SURFACE
        self.scene = WarehouseScene(sim)
        self.handles = {1: sim.getObject(self.ROOT + "/Robot1"),
                        2: sim.getObject(self.ROOT + "/Robot2"),
                        "human": sim.getObject(self.ROOT + "/Human")}
        for entity, xy in {1: STATIONS[1], 2: STATIONS[2], "human": (2.0, 2.0)}.items():
            self.set_position(entity, xy)
        self.dt = float(sim.getSimulationTimeStep())
        self.playback_speed = playback_speed
        self.started = False
        self.time = 0.0
        self.wall_start, self.sim_start = time.monotonic(), self.time
        if start:
            self.start(intro_seconds)

    def start(self, intro_seconds=0):
        time.sleep(intro_seconds)
        self.sim.setStepping(True)
        self.sim.startSimulation()
        self.started = True
        self.time = float(self.sim.getSimulationTime())
        self.wall_start, self.sim_start = time.monotonic(), self.time

    def position(self, entity):
        xyz = self.sim.getObjectPosition(self.handles[entity], -1)
        return float(xyz[0]), float(xyz[1])

    def set_position(self, entity, xy):
        self.sim.setObjectPosition(self.handles[entity], -1, [xy[0], xy[1], self.surface])

    def step(self):
        self.sim.step()
        self.time = float(self.sim.getSimulationTime())
        remaining = (self.time - self.sim_start) / self.playback_speed - (time.monotonic() - self.wall_start)
        if remaining > 0:
            time.sleep(remaining)

    def display_event(self, event, payload):
        if event == "PREPARE":
            self.scene.status("preparing")
        elif event == "NORM_COMMITTED":
            self.scene.status("active" if payload["closed"] else "open")

    def close(self):
        if self.started:
            self.sim.stopSimulation()
            self.sim.setStepping(False)
