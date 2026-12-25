"""The simulation: every five seconds, each intersection says which way gets the green light."""
import numpy as np

import libsumo
import sumolib

from .city import SIDE, build, network
from .traffic import HOUR, write

STEP, YELLOW, LEAST_GREEN = 5, 3, 10            # seconds
# Links around an intersection: right, straight, straight, left, for north, east, south, west
PHASES = ['GGGrrrrrGGGrrrrr', 'rrrGrrrrrrrGrrrr', 'rrrrGGGrrrrrGGGr', 'rrrrrrrGrrrrrrrG']
SERVES = [(0, 4), (1, 5), (2, 6), (3, 7)]       # which queues move in each phase: north 0-1, east 2-3, south 4-5, west 6-7 (straight, left)
LOCAL, BORDER = 26, 20                          # numbers seen by the cameras, and told by the neighbours


class World:
    length = HOUR               # seconds of traffic

    def __init__(self, seed, broken=0, cars_per_hour=None, sumo_seed=None, frozen=0, empty=0, dark=0):
        self.file, self.cars = write(seed, cars_per_hour)
        self.seed = seed if sumo_seed is None else sumo_seed
        self.lay_out()
        # Intersections whose cameras do not work during this hour
        self.blind = np.zeros(self.count, bool)
        self.blind[np.random.default_rng([seed, 77]).permutation(self.count)[:broken]] = True
        if dark:                # a whole square of the city goes silent, for example after a power cut
            row, column = np.random.default_rng([seed, 76]).integers(0, SIDE - dark + 1, 2)
            place = np.array([(ord(name[0]) - 65, int(name[1:])) for name in self.names])
            self.blind |= ((place >= (column, row)) & (place < (column + dark, row + dark))).all(1)
        # Cameras that will freeze: they keep showing the same picture, and nobody is told
        order = np.random.default_rng([seed, 78]).permutation(self.count)
        order = order[~self.blind[order]]
        self.freezes = np.isin(np.arange(self.count), order[:frozen])
        # Cameras of one side that will say "nobody", whatever comes
        self.empties = np.zeros((self.count, 4), bool)
        self.empties[order[frozen:frozen + empty], np.random.default_rng([seed, 79]).integers(0, 4, empty)] = True
        self.fault_at = 600

    def network_file(self):
        return build()

    def lay_out(self):
        """Find, for each intersection, its cameras and its neighbours."""
        net = network()
        self.names = sorted(light.getID() for light in net.getTrafficLights())
        place = {name: i for i, name in enumerate(self.names)}
        self.lanes, self.near, self.far, self.neighbour = [], [], [], []
        for name in self.names:
            links = {index: lane for lane, _, index in net.getTLS(name).getConnections()}
            lanes, close, far, around = [], [], [], []
            for side in range(4):
                near = links[4 * side].getEdge()                         # the last 80 metres: what the camera sees
                before = next(iter(near.getIncoming()))                  # the rest of the road: nobody sees it
                lanes.append([lane.getID() for lane in near.getLanes()])
                close.append(near.getID())
                far.append(before.getID())
                around.append(place.get(before.getFromNode().getID(), -1))
            self.lanes.append(lanes)
            self.near.append(close)
            self.far.append(far)
            self.neighbour.append(around)
        self.count = len(self.names)
        self.lights = [PHASES] * self.count                              # what each phase looks like, at each intersection

    def start(self):
        try:
            libsumo.close()
        except Exception:
            pass
        libsumo.start([sumolib.checkBinary('sumo'), '-n', str(self.network_file()), '-r', str(self.file), '--seed', str(self.seed % 2**31), '--no-step-log', '--no-warnings',
                       '--time-to-teleport', '-1', '--waiting-time-memory', '1000', '--step-length', '1'])
        self.phase = np.zeros(self.count, int)
        self.since = np.full(self.count, LEAST_GREEN)
        self.waited = np.zeros((self.count, 4))      # seconds since each phase was last green
        self.second = 0
        self.lost = 0.0             # car-seconds spent in the city, or waiting to enter it
        for name, lights in zip(self.names, self.lights):
            libsumo.trafficlight.setRedYellowGreenState(name, lights[0])
        self.sent, self.on_road = np.zeros((6, self.count, 4)), [[set()] * 4 for _ in range(self.count)]
        self.met, self.in_camera = np.zeros((self.count, 4)), [[set()] * 4 for _ in range(self.count)]
        self.look()
        return self

    def look(self):
        lane = libsumo.lane
        self.stopped, self.seen = np.zeros((self.count, 8)), np.zeros((self.count, 8))
        arrived = np.zeros((self.count, 4))
        for i in range(self.count):
            for side in range(4):
                *through, left = self.lanes[i][side]
                self.stopped[i, 2 * side] = sum(lane.getLastStepHaltingNumber(x) for x in through)
                self.stopped[i, 2 * side + 1] = lane.getLastStepHaltingNumber(left)
                self.seen[i, 2 * side] = sum(lane.getLastStepVehicleNumber(x) for x in through)
                self.seen[i, 2 * side + 1] = lane.getLastStepVehicleNumber(left)
                now = set(libsumo.edge.getLastStepVehicleIDs(self.far[i][side]))
                arrived[i, side] = len(now - self.on_road[i][side])
                self.on_road[i][side] = now
                here = set(libsumo.edge.getLastStepVehicleIDs(self.near[i][side]))
                self.met[i, side] = len(here - self.in_camera[i][side])     # cars that came into view in the last five seconds
                self.in_camera[i][side] = here
        frozen = self.freezes & (self.second >= self.fault_at)
        if frozen.any():        # a frozen camera sees no new car, neither coming nor leaving
            self.met[frozen] = 0
            for i, around in enumerate(self.neighbour):
                arrived[i] *= [j < 0 or not frozen[j] for j in around]
        self.sent = np.concatenate([arrived[None], self.sent[:-1]])     # cars that entered each road, in steps of five seconds, newest first
        # What the cameras really give: nothing, when they are broken
        works = ~self.blind[:, None]
        fresh = self.stopped * works, self.seen * works
        if frozen.any():
            fresh = tuple(np.where(frozen[:, None], old, new) for old, new in zip((self.stopped_seen, self.all_seen), fresh))
        if self.second >= self.fault_at and self.empties.any():
            hole = np.repeat(self.empties, 2, axis=1)
            fresh = tuple(np.where(hole, 0, x) for x in fresh)
            self.met[self.empties] = 0
        self.stopped_seen, self.all_seen = fresh

    def may_change(self):
        return self.since >= LEAST_GREEN

    def step(self, wanted):
        """Move five seconds. An intersection that changes shows yellow first."""
        wanted = np.where(self.may_change(), wanted, self.phase)
        changing = wanted != self.phase
        for i in np.flatnonzero(changing):
            libsumo.trafficlight.setRedYellowGreenState(self.names[i], self.lights[i][self.phase[i]].replace('G', 'y').replace('g', 'y'))
        for second in range(STEP):
            if second == YELLOW:
                for i in np.flatnonzero(changing):
                    libsumo.trafficlight.setRedYellowGreenState(self.names[i], self.lights[i][wanted[i]])
            libsumo.simulationStep()
            self.lost += libsumo.vehicle.getIDCount() + len(libsumo.simulation.getPendingVehicles())
        self.since = np.where(changing, STEP - YELLOW, self.since + STEP)
        self.phase = wanted
        self.waited = (self.waited + STEP) * (np.eye(4)[wanted] == 0)
        self.second += STEP
        self.look()
        return self.second >= self.length

    def road_stopped(self):
        """Cars standing still on all the roads that lead to each intersection, seen or not. Used only to teach."""
        far = np.array([[libsumo.edge.getLastStepHaltingNumber(road) for road in roads] for roads in self.far])
        return self.stopped.sum(1) + far.sum(1)

    # What each intersection knows

    def local(self):
        """From its own cameras: cars stopped, all cars, whether they work. From its own clock: its light, since when, and how long each side has waited."""
        light = np.eye(4)[self.phase]
        return np.concatenate([self.stopped_seen / 10, self.all_seen / 10, light, np.minimum(self.since, 60)[:, None] / 60, self.blind[:, None], np.minimum(self.waited, 180) / 90], axis=1)

    def border(self):
        """What each neighbour says about the shared road. It can only say what it knows: a blind neighbour is silent."""
        told = np.zeros((self.count, 4, 5))
        for i in range(self.count):
            for side in range(4):
                j = self.neighbour[i][side]
                if j < 0 or self.blind[j]:
                    continue
                facing = (side + 2) % 4                                                             # the shared road, seen from the other end
                told[i, side] = (self.sent[:3, i, side].sum() / 8, self.sent[3:, i, side].sum() / 8,  # cars sent to me in the last 15 s, and the 15 s before
                                 (self.stopped[j, 2 * facing] + self.stopped[j, 2 * facing + 1]) / 10,  # queue in front of the cars I send
                                 float(self.phase[j] == (0 if side % 2 == 0 else 2)),                 # its straight traffic flows along our road
                                 1)                                                                   # "I am here": silence means that something is wrong
        return told.reshape(self.count, BORDER)

    def result(self):
        """Average time that a car spends to cross the city, in seconds."""
        return self.lost / max(1, self.cars)
