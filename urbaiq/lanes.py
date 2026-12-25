"""A city where lanes can change direction.

Each road has two lanes each way, as before. The lane near the middle can be lent to the other side: 2 + 2 becomes 3 + 1.
A lent lane opens for the borrower only when the last car of the lender has left it.
"""
import math
import os
import random
import subprocess
from functools import lru_cache

import libsumo
import numpy as np
import sumolib

from .city import HERE, ROAD, SIDE
from .world import STEP, World

NET = HERE / f'lanes{SIDE}.net.xml'
CAMERA = 80                     # metres before the lights, with one more lane for turning left
AROUND = [(0, 1), (1, 0), (0, -1), (-1, 0)]     # north, east, south, west
FAIR, LEND = 0, 1               # a road with 2 + 2 lanes, or with 3 lanes for one side and 1 for the other
ALWAYS, MINE, YOURS, LEFT = 0, 1, 2, 3          # lanes from the pavement: always open, mine unless I lend it, borrowed, turning left


def name(x, y):
    return f'{chr(65 + x)}{y}' if 0 <= x < SIDE and 0 <= y < SIDE else f'g{x + 1}_{y + 1}'


def build():
    """Every road has all the lanes it may need. The simulation closes those that belong to the other side."""
    if NET.exists():
        return NET
    HERE.mkdir(parents=True, exist_ok=True)
    draft = lambda kind: HERE / f'draft{os.getpid()}.{kind}.xml'
    nodes, edges, links = [], [], []
    inside = [(x, y) for x in range(SIDE) for y in range(SIDE)]
    for x, y in inside:
        nodes.append(f'<node id="{name(x, y)}" x="{x * ROAD}" y="{y * ROAD}" type="traffic_light"/>')
        for dx, dy in AROUND:
            me, other = name(x, y), name(x + dx, y + dy)
            if other.startswith('g'):
                nodes.append(f'<node id="{other}" x="{(x + dx) * ROAD}" y="{(y + dy) * ROAD}" type="priority"/>')
                edges.append(f'<edge id="{me}{other}" from="{me}" to="{other}" numLanes="3" speed="13.9"/>')
            # The road that comes to me from there: a long part, then the part that the camera sees
            nodes.append(f'<node id="{other}{me}c" x="{x * ROAD + dx * CAMERA}" y="{y * ROAD + dy * CAMERA}" type="priority"/>')
            edges.append(f'<edge id="{other}{me}" from="{other}" to="{other}{me}c" numLanes="3" speed="13.9"/>')
            edges.append(f'<edge id="{other}{me}n" from="{other}{me}c" to="{me}" numLanes="4" speed="13.9"/>')
            for lane in range(3):
                links += [f'<connection from="{other}{me}" to="{other}{me}n" fromLane="{lane}" toLane="{to}"/>' for to in (lane, LEFT)]
        for side in range(4):
            come = f'{name(x + AROUND[side][0], y + AROUND[side][1])}{name(x, y)}n'
            go = [name(x, y) + name(x + dx, y + dy) for dx, dy in AROUND]
            right, straight, left = go[(side - 1) % 4], go[(side + 2) % 4], go[(side + 1) % 4]
            links += [f'<connection from="{come}" to="{to}" fromLane="{a}" toLane="{b}"/>' for to, a, b in
                      [(right, 0, 0), (straight, 0, 0), (straight, 1, 1), (straight, 1, 0), (straight, 2, 2), (straight, 2, 1), (left, 3, 1), (left, 3, 0)]]
    for kind, rows in (('nod', nodes), ('edg', edges), ('con', links)):
        tag = {'nod': 'nodes', 'edg': 'edges', 'con': 'connections'}[kind]
        draft(kind).write_text(f'<{tag}>\n' + '\n'.join(dict.fromkeys(rows)) + f'\n</{tag}>\n')
    subprocess.run([sumolib.checkBinary('netconvert'), '-n', str(draft('nod')), '-e', str(draft('edg')), '-x', str(draft('con')),
                    '--no-turnarounds', 'true', '-o', str(draft('net'))], check=True, capture_output=True)
    draft('net').replace(NET)               # in one move: several simulations may start together
    return NET


@lru_cache(maxsize=1)
def network():
    return sumolib.net.readNet(str(build()))


class LaneWorld(World):
    """The same city and the same cameras, with lanes that can be lent."""

    def network_file(self):
        return build()

    def lay_out(self):
        self.names = [name(x, y) for x in range(SIDE) for y in range(SIDE)]
        place = {n: i for i, n in enumerate(self.names)}
        self.lanes, self.near, self.far, self.neighbour, self.lights, self.away = [], [], [], [], [], []
        for x in range(SIDE):
            for y in range(SIDE):
                others = [name(x + dx, y + dy) for dx, dy in AROUND]
                roads = [other + name(x, y) for other in others]
                self.far.append(roads)
                self.near.append([road + 'n' for road in roads])
                self.lanes.append([[f'{road}n_{lane}' for lane in range(4)] for road in roads])
                self.neighbour.append([place.get(other, -1) for other in others])
                self.away.append([name(x, y) + other for other in others])
                # Which links are green in each phase
                links = {index: (self.near[-1].index(a.getEdge().getID()), a.getIndex(), b.getIndex()) for a, b, index in network().getTLS(name(x, y)).getConnections()}
                self.lights.append([''.join('r' if (2 * (side % 2) + (lane == LEFT)) != phase else 'g' if lane in (1, 2) and to != lane or (lane == LEFT and to == 0) else 'G'
                                            for side, lane, to in (links[k] for k in range(len(links)))) for phase in range(4)])
        self.count = len(self.names)

    def start(self):
        super().start()
        self.pairs = {}         # every road once: (its two directions), and which one borrows: 0, or 1 and -1
        for i in range(self.count):
            for side in range(4):
                come, go = self.far[i][side], self.away[i][side]
                self.pairs.setdefault(tuple(sorted((come, go))), 0)
        self.wish = dict(self.pairs)
        self.flips = 0
        for a, b in self.pairs:
            for road in (a, b):
                self.open(road, YOURS, False)
        return self

    def parts(self, road, lane):
        return [f'{road}_{lane}'] + ([] if road[2:].startswith('g') else [f'{road}n_{lane}'])

    def open(self, road, lane, yes):
        for part in self.parts(road, lane):
            libsumo.lane.setAllowed(part, ['passenger'] if yes else ['authority'])

    def nobody(self, road, lane):
        return all(libsumo.lane.getLastStepVehicleNumber(part) == 0 for part in self.parts(road, lane))

    def lend(self, a, b, to):
        """Ask for one more lane from a to b (+1), from b to a (-1), or for a fair road (0), a and b in alphabetical order of the two directions."""
        self.wish[a, b] = to

    def step(self, wanted):
        for (a, b), now in self.pairs.items():
            wish = self.wish[a, b]
            if wish == now:
                continue
            if now:                                     # first give the lane back
                borrower, lender = (a, b) if now > 0 else (b, a)
                self.open(borrower, YOURS, False)
                if self.nobody(borrower, YOURS):
                    self.open(lender, MINE, True)
                    self.pairs[a, b] = 0
            else:
                borrower, lender = (a, b) if wish > 0 else (b, a)
                self.open(lender, MINE, False)
                if self.nobody(lender, MINE):
                    self.open(borrower, YOURS, True)
                    self.pairs[a, b] = wish
                    self.flips += 1
        return super().step(wanted)


# One day, squeezed into two hours: people cross the city from west to east in the morning, and come back in the evening

def way(rng, start, end):
    """A short way between two sides of the city, with one or two turns, as a list of crossroads."""
    def gate(side, k):
        return {'west': (-1, k), 'east': (SIDE, k), 'south': (k, -1), 'north': (k, SIDE)}[side]
    a, b = gate(start, rng.randrange(SIDE)), gate(end, rng.randrange(SIDE))
    flat_a, flat_b = start in ('west', 'east'), end in ('west', 'east')
    middle = rng.randrange(SIDE)
    if flat_a and flat_b:
        corners = [a, (middle, a[1]), (middle, b[1]), b]
    elif not flat_a and not flat_b:
        corners = [a, (a[0], middle), (b[0], middle), b]
    else:
        corners = [a, (b[0], a[1]) if flat_a else (a[0], b[1]), b]
    places = [a]
    for (x, y) in corners[1:]:
        while places[-1] != (x, y):
            u, v = places[-1]
            places.append((u + (x > u) - (x < u), v + (y > v) - (y < v)))
    return places


KINDS = ('usual', 'quiet', 'late', 'reversed')      # quiet: a holiday. late: rain, the rush comes 25 minutes late. reversed: a match on the other side


def day(seed, cars_per_hour=None, tide=None, kind='usual'):
    """The cars of one day. Most days look alike, but the rush is never exactly on time, nor equally strong."""
    rng, sides = random.Random(f'day {seed}'), ('west', 'east', 'south', 'north')
    level, tide = cars_per_hour or rng.uniform(4000, 6000), rng.uniform(.4, .7) if tide is None else tide
    rushes = [(1800 + rng.gauss(0, 400), 'west', 'east'), (5400 + rng.gauss(0, 400), 'east', 'west')]
    if kind == 'quiet':
        tide = 0
    if kind == 'late':
        rushes = [(peak + 1500 - 600 * k, a, b) for k, (peak, a, b) in enumerate(rushes)]
    if kind == 'reversed':
        rushes = [(peak, b, a) for peak, a, b in rushes]
    file, second, lines = HERE / f'day{SIDE}-{seed}-{cars_per_hour}-{tide:.3f}-{kind}.rou.xml', 0.0, []
    while True:
        second += rng.expovariate(level * 1.6 / 3600)
        if second >= 7200:
            break
        heights = [math.exp(-((second - peak) / 900) ** 2) for peak, _, _ in rushes]
        if rng.random() > (.5 + .9 * max(heights)) / 1.6:
            continue
        if rng.random() < tide * min(1, 1.3 * max(heights)):
            _, start, end = rushes[heights.index(max(heights))]
        else:
            start, end = rng.sample(sides, 2)
        names = [name(*place) for place in way(rng, start, end)]
        edges = ' '.join(f'{a}{b} {a}{b}n' if not b.startswith('g') else f'{a}{b}' for a, b in zip(names, names[1:]))
        lines.append(f'<vehicle id="{len(lines)}" depart="{second:.1f}" departLane="best" departSpeed="max"><route edges="{edges}"/></vehicle>')
    if not file.exists():
        build()
        file.write_text('<routes>\n<vType id="DEFAULT_VEHTYPE" sigma="0.5"/>\n' + '\n'.join(lines) + '\n</routes>\n')
    return file, len(lines)


class DayWorld(LaneWorld):
    length = 7200

    def __init__(self, seed, broken=0, cars_per_hour=None, tide=None, kind='usual', **options):
        super().__init__(seed, broken, cars_per_hour, **options)
        self.file, self.cars = day(seed, cars_per_hour, tide, kind)
