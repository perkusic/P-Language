"""Labeled teaching scene; all decorative geometry is non-respondable.

Coordinates in geometry.py remain the observation contract. Raised surfaces
keep the demonstration visible above the floor of CoppeliaSim's default scene.
"""
import math
import time
from .geometry import ZONE_CENTRES, STATIONS, BAY_Y

ROOT = "/WarehouseObserverPrototype"
VERSION = "SceneReadyV3AGV"
SURFACE = 0.12
BLUE = (0.18, 0.44, 0.88)
ORANGE = (0.95, 0.46, 0.08)
ZONE_COLOURS = ((0.35, 0.66, 0.93), (0.36, 0.78, 0.57), (0.43, 0.68, 0.94))


class WarehouseScene:
    REQUIRED = ("Floor", "Zone0", "Zone1", "Zone2", "Bay0", "Bay1", "Bay2",
                "Robot1", "Robot2", "Robot1/AGVFrame/SafetyBumper", "Robot2/AGVFrame/SafetyBumper",
                "Robot1/AGVFrame/Lidar", "Robot2/AGVFrame/Lidar", "Human", "Human/Head", "OverviewCamera",
                "Zone0Label", "Zone1Label", "Zone2Label", "V1Open", "V2Preparing", "V2Active", VERSION)

    def __init__(self, sim):
        self.sim = sim
        old = sim.getObject(ROOT, {"noError": True})
        intact = old != -1 and all(sim.getObject(ROOT + "/" + name, {"noError": True}) != -1
                                   for name in self.REQUIRED)
        if intact:
            self.root = old
        else:
            # Build fully before hiding an earlier prototype. Never delete a
            # user's scene, and never mistake an incomplete root for a ready one.
            self.root = sim.createDummy(0.01)
            sim.setObjectAlias(self.root, "WarehouseBuilding" + str(time.time_ns()))
            self._build()
            if old != -1:
                sim.setObjectAlias(old, "WarehousePrevious" + str(time.time_ns()))
                for handle in sim.getObjectsInTree(old, sim.handle_all, 0):
                    sim.setObjectInt32Param(handle, sim.objintparam_visibility_layer, 0)
            sim.setObjectAlias(self.root, ROOT[1:])
        self.handles = {name: sim.getObject(ROOT + "/" + name) for name in self.REQUIRED}
        self.last_status = None
        self.status("open")
        self.frame()

    def shape(self, name, size, xyz, colour, parent=None, primitive=None, angles=None):
        sim = self.sim
        obj = sim.createPrimitiveShape(sim.primitiveshape_cuboid if primitive is None else primitive,
                                       list(size), 0)
        sim.setObjectAlias(obj, name)
        sim.setObjectParent(obj, self.root if parent is None else parent, False)
        sim.setObjectInt32Param(obj, sim.shapeintparam_static, 1)
        sim.setObjectInt32Param(obj, sim.shapeintparam_respondable, 0)
        sim.setObjectPosition(obj, list(xyz), sim.handle_parent)
        if angles:
            sim.setObjectOrientation(obj, list(angles), sim.handle_parent)
        sim.setShapeColor(obj, None, sim.colorcomponent_ambient_diffuse, list(colour))
        return obj

    def label(self, name, text, xy, height=0.17, colour=(0.08, 0.10, 0.15), parent=None, z=None):
        sim = self.sim
        obj = sim.generateTextShape(text, list(colour), height, True)
        sim.setObjectAlias(obj, name)
        sim.setObjectParent(obj, self.root if parent is None else parent, False)
        sim.setObjectPosition(obj, [*xy, SURFACE + 0.055 if z is None else z], sim.handle_parent)
        for shape in sim.getObjectsInTree(obj, sim.sceneobject_shape, 0):
            sim.setObjectInt32Param(shape, sim.shapeintparam_static, 1)
            sim.setObjectInt32Param(shape, sim.shapeintparam_respondable, 0)
        return obj

    def body(self, name, xy):
        handle = self.sim.createDummy(0.005)
        self.sim.setObjectAlias(handle, name)
        self.sim.setObjectParent(handle, self.root, False)
        self.sim.setObjectPosition(handle, [*xy, SURFACE], self.sim.handle_parent)
        return handle

    def _build(self):
        sim = self.sim
        self.shape("Floor", (10.2, 5.7, 0.08), (2, 0.15, SURFACE - 0.06), (0.91, 0.93, 0.95))
        self.label("Title", "WAREHOUSE FLEET", (-0.4, 2.45), 0.25)
        for z, x in enumerate(ZONE_CENTRES):
            self.shape("Zone" + str(z), (1.97, 1, 0.025), (x, 0, SURFACE - 0.015), ZONE_COLOURS[z])
            self.label("Zone" + str(z) + "Label", "ZONE " + str(z), (x, 0.73), 0.21)
            self.shape("Bay" + str(z), (0.9, 1, 0.025), (x, BAY_Y, SURFACE - 0.015), (0.72, 0.55, 0.88))
            self.shape("BayAccess" + str(z), (0.55, 0.3, 0.02), (x, -0.65, SURFACE - 0.015), (0.80, 0.76, 0.86))
            self.label("Bay" + str(z) + "Label", "BAY " + str(z), (x, -2.10), 0.17)
        for index, x in enumerate((-1, 1, 3, 5)):
            self.shape("ZoneBoundary" + str(index), (0.035, 1.08, 0.015), (x, 0, SURFACE + 0.008), (1, 0.84, 0.12))
        for y in (-0.52, 0.52):
            self.shape("CorridorEdge" + str(y).replace(".", ""), (6.03, 0.035, 0.015),
                       (2, y, SURFACE + 0.008), (1, 0.84, 0.12))
        for rid, station in STATIONS.items():
            letter = "A" if rid == 1 else "B"
            self.shape("Station" + letter, (1.2, 1.3, 0.025), (*station, SURFACE - 0.015), (0.55, 0.82, 0.83))
            self.label("Station" + letter + "Label", "STATION " + letter, (station[0], 1.0), 0.18)
            robot = self.body("Robot" + str(rid), station)
            colour = BLUE if rid == 1 else ORANGE
            self.agv(robot, rid, colour)
            self.label("AGV" + str(rid) + "StartLabel", "AGV " + str(rid),
                       (station[0], -0.90), 0.17, colour)
        human = self.body("Human", (2, 2))
        self._human_and_camera(human)

    def agv(self, robot, rid, colour):
        """Procedural load-carrying AGV, entirely inside the 0.4 m footprint.

        Wheels, scanner and bumper are visual parts, not simulated sensors or
        a differential-drive controller. Robot1/2 remain the event-contract IDs.
        """
        sim = self.sim
        frame = sim.createDummy(0.001)
        sim.setObjectAlias(frame, "AGVFrame")
        sim.setObjectParent(frame, robot, False)
        sim.setObjectOrientation(frame, [0, 0, math.pi / 2 if rid == 1 else -math.pi / 2], sim.handle_parent)
        self.shape("SafetyBumper", (0.38, 0.39, 0.045), (0, 0, 0.065), (0.08, 0.10, 0.12), frame)
        self.shape("Chassis", (0.33, 0.35, 0.065), (0, 0, 0.11), colour, frame)
        self.shape("LoadDeck", (0.31, 0.28, 0.015), (0, 0.025, 0.15), (0.70, 0.75, 0.79), frame)
        for index in range(3):
            self.shape("PalletSlat" + str(index), (0.23, 0.035, 0.018),
                       (0, 0.02 + index * 0.05, 0.165), (0.72, 0.54, 0.32), frame)
        self.shape("Package", (0.18, 0.14, 0.065), (0, 0.07, 0.205), (0.74, 0.56, 0.34), frame)
        self.shape("PackageStrap", (0.025, 0.145, 0.005), (0, 0.07, 0.24), (0.94, 0.87, 0.64), frame)
        self.shape("Lidar", (0.065, 0.065, 0.04), (0.11, -0.12, 0.17), (0.15, 0.17, 0.20),
                   frame, sim.primitiveshape_cylinder)
        self.shape("ScannerWindow", (0.068, 0.068, 0.012), (0.11, -0.12, 0.17), (0.12, 0.82, 0.91),
                   frame, sim.primitiveshape_cylinder)
        self.shape("StopButton", (0.025, 0.025, 0.014), (-0.12, -0.12, 0.155), (0.95, 0.07, 0.06),
                   frame, sim.primitiveshape_cylinder)
        self.shape("IdentificationPlate", (0.20, 0.07, 0.007), (-0.015, -0.075, 0.16), (0.96, 0.97, 0.98), frame)
        self.label("AGVLabel", "AGV " + str(rid), (-0.015, -0.075), 0.042, (0.06, 0.09, 0.12), frame, z=0.166)
        for x in (-0.10, 0.10):
            self.shape("Headlight" + str(x), (0.045, 0.004, 0.02), (x, -0.197, 0.09), (0.90, 1, 1), frame)
        for index, (x, y) in enumerate(((-0.17, -0.11), (-0.17, 0.11), (0.17, -0.11), (0.17, 0.11))):
            self.shape("Wheel" + str(index), (0.11, 0.11, 0.04), (x, y, 0.055), (0.08, 0.09, 0.10),
                       frame, sim.primitiveshape_cylinder, (0, math.pi / 2, 0))

    def _human_and_camera(self, human):
        sim = self.sim
        self.shape("Torso", (0.18, 0.12, 0.25), (0, 0, 0.46), (1, 0.62, 0.04), human)
        self.shape("Head", (0.16, 0.16, 0.16), (0, 0, 0.70), (0.95, 0.76, 0.54), human, sim.primitiveshape_spheroid)
        self.shape("Face", (0.09, 0.025, 0.04), (0, -0.075, 0.71), (0.12, 0.18, 0.24), human)
        for side in (-1, 1):
            self.shape("Arm" + str(side), (0.045, 0.10, 0.25), (side * 0.12, 0, 0.46), (0.95, 0.76, 0.54), human)
            self.shape("Leg" + str(side), (0.06, 0.09, 0.24), (side * 0.06, 0, 0.20), (0.15, 0.24, 0.40), human)
            self.shape("Shoe" + str(side), (0.08, 0.15, 0.05), (side * 0.06, -0.02, 0.055), (0.10, 0.12, 0.14), human)
        self.label("HumanLabel", "HUMAN", (2.75, 2.25), 0.17)
        self.label("HumanAccessLabel", "HUMAN ACCESS", (3.65, 1.45), 0.14)
        for index in range(6):
            self.shape("HumanPath" + str(index), (0.05, 0.10, 0.012),
                       (2, 0.90 + index * 0.17, SURFACE + 0.01), (0.20, 0.28, 0.35))
        self.label("V1Open", "V1   NORMAL OPERATION", (2, -2.55), 0.17, (0.06, 0.40, 0.23))
        self.label("V2Preparing", "V2   CLEARING ZONE 1", (2, -2.55), 0.17, (0.65, 0.35, 0.02))
        self.label("V2Active", "V2   HUMAN ACCESS   ZONE 1 CLOSED", (2, -2.55), 0.17, (0.70, 0.08, 0.10))
        original = sim.adjustView(0, -1, 512)
        if original < 0:
            raise RuntimeError("Open a normal 3D camera view in CoppeliaSim before preparing the warehouse.")
        camera = sim.copyPasteObjects([original], 0)[0]
        sim.setObjectAlias(camera, "OverviewCamera")
        sim.setObjectParent(camera, self.root, True)
        marker = sim.createDummy(0.001)
        sim.setObjectAlias(marker, VERSION)
        sim.setObjectParent(marker, self.root, False)

    def visible(self, handle, enabled):
        for obj in self.sim.getObjectsInTree(handle, self.sim.handle_all, 0):
            self.sim.setObjectInt32Param(obj, self.sim.objintparam_visibility_layer, 1 if enabled else 0)

    def status(self, phase):
        if phase == self.last_status:
            return
        self.last_status = phase
        for name, active in (("V1Open", phase == "open"), ("V2Preparing", phase == "preparing"),
                             ("V2Active", phase == "active")):
            self.visible(self.handles[name], active)
        colour = ZONE_COLOURS[1] if phase == "open" else ((1, 0.68, 0.12) if phase == "preparing" else (0.92, 0.25, 0.24))
        self.sim.setShapeColor(self.handles["Zone1"], None, self.sim.colorcomponent_ambient_diffuse, list(colour))

    def frame(self):
        sim = self.sim
        camera = self.handles["OverviewCamera"]
        a, b = 0.814, 0.581
        norm = math.hypot(a, b)
        a, b = a / norm, b / norm
        sim.setObjectMatrix(camera, [-1, 0, 0, 2, 0, a, b, -7.5, 0, b, -a, 10.5], sim.handle_world)
        sim.adjustView(0, camera, 0, "Warehouse fleet: zones, bays and human access")
        if sim.cameraFitToView(0, [self.handles["Floor"]], 1, 0.90) != 1:
            raise RuntimeError("Could not frame the warehouse camera in the main 3D view.")
