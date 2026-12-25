"""Signs that share the traffic between the roads.

Every driver knows the closest way, and it is often the same one. Here each crossroad has a sign: "to this exit, go left".
Nobody needs a phone. The signs are computed like the internet finds its ways: each crossroad only tells its neighbours
how long it takes to reach each exit from there.
"""
import os
import random
import re

import libsumo
import numpy as np

from . import lanes
from .city import HERE, SIDE
from .lanes import AROUND, LaneWorld, name
from .world import STEP

SPEED = 13.9
LEFT, STRAIGHT, RIGHT = 1, 2, 3
LOSES = np.array([12., 0, 4])   # seconds lost to turn left, go straight on, turn right
LIGHT, CARE = 8, 3              # seconds for the lights, and for each car already on a road: a full road costs more than it takes
BAY = 12                        # seconds for each car that waits to turn left
MEMORY = 10                     # seconds


def lengths(city):
    """Real blocks are not all equal, so that one way is closer than the others."""
    rng = random.Random(f'city {city}')
    result = {}
    for x in range(-1, SIDE + 1):
        for y in range(-1, SIDE + 1):
            for dx, dy in ((1, 0), (0, 1)):
                a, b = name(x, y), name(x + dx, y + dy)
                result[a + b] = result[b + a] = rng.uniform(180, 340)
    return result


def build(city):
    net = HERE / f'blocks{SIDE}-{city}.net.xml'
    if net.exists():
        return net
    lanes.build()
    size = lengths(city)
    text = lanes.NET.read_text()

    def edge(match):
        road = match.group(1)
        if road.startswith(':') or road.endswith('n'):
            return match.group(0)
        long = size[road] - (0 if road[2:].startswith('g') else lanes.CAMERA)
        return re.sub(r'(<lane [^>]*?length=")[\d.]+', lambda m: f'{m.group(1)}{long:.2f}', match.group(0))
    text = re.sub(r'<edge id="([^"]+)".*?</edge>', edge, text, flags=re.S)
    draft = HERE / f'draft{os.getpid()}.blocks'
    draft.write_text(text)
    draft.replace(net)
    return net


def exits():
    return [name(x + dx, y + dy) for x in range(SIDE) for y in range(SIDE) for dx, dy in AROUND if name(x + dx, y + dy).startswith('g')]


class SignWorld(LaneWorld):
    """Everybody knows the closest way. phones: share of drivers with a live map, who take the fastest way for themselves.
    follow: share of drivers who do what the signs say. The rest keep the closest way."""

    def __init__(self, seed, city=0, cars_per_hour=None, follow=0, phones=0, **options):
        super().__init__(seed, **options)
        self.city, self.follow, self.phones = city, follow, phones
        self.size = lengths(city)
        rng = random.Random(f'cars {seed}')
        level = cars_per_hour or rng.uniform(7500, 9500)
        doors = exits()
        self.heads = {}         # where each driver goes, and what guides him
        lines, second = [], 0.0
        pull = [rng.uniform(.4, 1.6) for _ in doors]
        while (second := second + rng.expovariate(level / 3600)) < 3600:
            start, end = rng.choices(doors, pull)[0], rng.choices(doors, pull[::-1])[0]
            if start == end:
                continue
            luck = rng.random()
            car = str(len(lines))
            self.heads[car] = (end, luck)
            way = self.closest(start, end)
            lines.append(f'<vehicle id="{car}" depart="{second:.1f}" departLane="best" departSpeed="max"><route edges="{" ".join(way)}"/></vehicle>')
        self.file, self.cars = HERE / f'signs{SIDE}-{city}-{seed}-{cars_per_hour}.rou.xml', len(lines)
        if not self.file.exists():
            draft = self.file.with_suffix(f'.{random.random()}')
            draft.write_text('<routes>\n<vType id="DEFAULT_VEHTYPE" sigma="0.5"/>\n' + '\n'.join(lines) + '\n</routes>\n')
            draft.replace(self.file)

    def network_file(self):
        return build(self.city)

    def edges(self, road):
        return [road] if road[2:].startswith('g') else [road, road + 'n']

    def links(self):
        """What follows each road: straight on, or a turn. Turning back is not allowed."""
        self.enters = {self.far[i][s]: (i, s) for i in range(self.count) for s in range(4)}
        self.all = [*self.enters, *(r for i in range(self.count) for r in self.away[i] if r[2:].startswith('g'))]
        self.number = {r: k for k, r in enumerate(self.all)}
        self.doors = {door: k for k, door in enumerate(exits())}
        self.after = np.array([[self.number[self.away[i][(s + t) % 4]] for t in (LEFT, STRAIGHT, RIGHT)] for i, s in self.enters.values()])
        self.inside = len(self.enters)
        # Seconds to each exit: nothing for the road that leads out by this door, never by another
        self.far_away = np.full((len(self.all), len(self.doors)), 1e6)
        for road in self.all[self.inside:]:
            self.far_away[self.number[road], self.doors[road[2:]]] = 0
        self.free = np.array([self.size[r] / SPEED for r in self.enters])

    def ask(self, told, cost, left):
        """Each crossroad hears from its neighbours how far each exit is, adds its own road, and keeps the best turn."""
        ways = told[self.after] + LOSES[None, :, None]
        ways[:, 0] += left[:, None]
        new = told.copy()
        new[:self.inside] = np.minimum(1e6, cost[:, None] + ways.min(1))
        return new, ways.argmin(1)

    def settle(self, cost, left):
        """Ask again and again, until nothing changes: what a phone with a perfect map would know."""
        told = self.far_away
        while True:
            new, turn = self.ask(told, cost, left)
            if np.array_equal(new, told):
                return new, turn
            told = new

    def path(self, turn, road, door):
        """Follow the signs from one road to an exit. None if they go round in circles, which can happen while they change."""
        way, k, door = [road], self.number[road], self.doors[door]
        while k < self.inside:
            k = self.after[k, turn[k, door]]
            way.append(self.all[k])
            if len(way) > 40:
                return None
        return way

    def closest(self, start, end):
        if not hasattr(self, 'plain'):
            self.links()
            self.plain, self.known = self.settle(self.free, np.zeros(self.inside))[1], {}
        if (start, end) not in self.known:
            first = next(r for r in self.enters if r.startswith(start) and not r[2:].startswith('g') and len(r) == len(start) + 2)
            self.known[start, end] = [e for r in self.path(self.plain, first, end) for e in self.edges(r)]
        return self.known[start, end]

    def start(self):
        super().start()
        self.on = {r: set() for r in self.enters}
        self.count_of = np.zeros(self.inside)           # cars on each road, smoothed
        self.told, _ = self.settle(self.free, np.zeros(self.inside))
        self.guide()
        return self

    def think(self, fresh):
        """For the cities that do more than show signs. fresh: the cars that just entered each road."""

    def crowd(self):
        """How crowded each road is, in cars on two lanes."""
        return self.count_of

    def detour(self):
        """Seconds added to each left turn, to send cars around the block."""
        return 0

    def guide(self):
        """Count the cars of each road, refresh the signs, and let the cars that arrive read them."""
        fresh, cars_now = {}, np.zeros(self.inside)
        for k, road in enumerate(self.enters):
            now = set(libsumo.edge.getLastStepVehicleIDs(road))
            fresh[road], self.on[road] = now - self.on[road], now
            cars_now[k] = len(now) + libsumo.edge.getLastStepVehicleNumber(road + 'n')
        self.count_of += STEP / MEMORY * (cars_now - self.count_of)
        left = np.array([BAY * self.stopped[i, 2 * side + 1] for i, side in self.enters.values()])
        self.think(fresh)
        if self.follow:
            self.told, signs = self.ask(self.told, self.free + LIGHT + CARE * self.crowd(), left + self.detour())
        if self.phones and self.second % 10 == 0:
            self.map = self.settle(np.array([min(900, libsumo.edge.getTraveltime(r) + libsumo.edge.getTraveltime(r + 'n')) for r in self.enters]), left)[1]
        for road, cars in fresh.items():
            for car in cars:
                door, luck = self.heads[car]
                if luck < self.phones + self.follow:
                    way = self.path(self.map if luck < self.phones else signs, road, door)
                    if way:
                        libsumo.vehicle.setRoute(car, [e for r in way for e in self.edges(r)])

    def step(self, wanted):
        done = super().step(wanted)
        self.guide()
        return done
