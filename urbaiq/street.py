"""Real streets, from OpenStreetMap.

The roads, their directions, their lanes and their lights are real. The traffic is invented: nobody gave us counts.
Most crossroads of an old neighbourhood have no lights, so here only the signs of level 8 work.

    python -m urbaiq.street results 100 busy
"""
import json
import multiprocessing as mp
import os
import random
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import libsumo
import numpy as np
import sumolib

from .city import HERE
from .compare import interval

MAPS = Path(__file__).parent.parent / 'maps'
STEP, HOUR = 5, 3600
SPEEDS = {'residential': 30 / 3.6}              # km/h in small streets, and everywhere else
SPEED = 50 / 3.6
TURNS = {'l': 8, 'L': 8, 'r': 3, 'R': 3, 's': 0, 't': 60}               # seconds lost by the direction of a turn
CARE = 3                        # seconds for each car on one lane
ROUNDS = 10                     # how many crossroads a message can cross between two looks at the traffic
PUSH = .5                       # how much drivers force their way into a crossroad without lights: 0 never, 1 always
STUCK = 120                     # seconds before the simulator lifts a car out of a knot that real drivers would solve


def build(place):
    net = HERE / f'{place}.net.xml'
    if net.exists():
        return net
    HERE.mkdir(parents=True, exist_ok=True)
    draft = HERE / f'draft{os.getpid()}.net.xml'
    subprocess.run([sumolib.checkBinary('netconvert'), '--osm-files', str(MAPS / f'{place}.osm.xml'), '-o', str(draft), '--geometry.remove', '--roundabouts.guess',
                    '--junctions.join', '--tls.guess-signals', '--tls.discard-simple', '--tls.join', '--tls.default-type', 'actuated', '--no-turnarounds',
                    '--keep-edges.by-vclass', 'passenger', '--remove-edges.isolated', '--keep-edges.components', '1', '--output.street-names'], check=True, capture_output=True)

    def slow(match):
        kind = re.search(r'type="highway\.(\w+)"', match.group(0))
        speed = SPEEDS.get(kind.group(1), SPEED) if kind else SPEED
        return re.sub(r'speed="[\d.]+"', f'speed="{speed:.2f}"', match.group(0))
    draft.write_text(re.sub(r'<edge id="[^":][^"]*".*?</edge>', slow, draft.read_text(), flags=re.S))
    draft.replace(net)
    return net


@lru_cache(maxsize=2)
def network(place):
    return sumolib.net.readNet(str(build(place)))


def border(place):
    """Tells if a crossroad is at the edge of the map. A street that stops anywhere else is a dead end, not a way out."""
    head = build(place).read_text()[:20000]
    x0, y0, x1, y1 = map(float, re.search(r'convBoundary="([^"]+)"', head).group(1).split(','))
    lon0, lat0, lon1, lat1 = map(float, re.search(r'origBoundary="([^"]+)"', head).group(1).split(','))
    west, south, east, north = (float(re.search(rf'{side}="([^"]+)"', (MAPS / f'{place}.osm.xml').read_text()[:2000]).group(1)) for side in ('minlon', 'minlat', 'maxlon', 'maxlat'))
    left, right = (x0 + (lon - lon0) / (lon1 - lon0) * (x1 - x0) for lon in (west, east))
    down, up = (y0 + (lat - lat0) / (lat1 - lat0) * (y1 - y0) for lat in (south, north))

    def test(node, near=25):
        x, y = node.getCoord()
        return x < left + near or x > right - near or y < down + near or y > up - near
    return test


class Street:
    """One hour in a real neighbourhood. phones: share of drivers with a live map. follow: share who do what the signs say."""

    def __init__(self, seed, place='maarif', cars_per_hour=3400, phones=0, follow=0):
        self.seed, self.place, self.phones, self.follow = seed, place, phones, follow
        self.read(network(place))
        rng = random.Random(f'street {seed}')
        doors_in = [k for k, e in enumerate(self.edges) if not e.getIncoming() and self.border(e.getFromNode())]
        weight = lambda k: self.edges[k].getLaneNumber() ** 1.5 * self.pull[k]
        self.pull = {k: rng.uniform(.5, 1.5) for k in doors_in + self.doors}
        self.usual, self.usual_turn = self.settle(self.free)
        lines, self.heads, second = [], {}, 0.0
        while (second := second + rng.expovariate(cars_per_hour / HOUR)) < HOUR:
            start, door = rng.choices(doors_in, [weight(k) for k in doors_in])[0], rng.choices(range(len(self.doors)), [weight(k) for k in self.doors])[0]
            way = self.path(self.usual_turn, start, door)
            if way is None or len(way) < 4:
                continue
            car = str(len(lines))
            self.heads[car] = (door, rng.random())
            lines.append(f'<vehicle id="{car}" depart="{second:.1f}" departLane="best" departSpeed="max"><route edges="{" ".join(self.name[k] for k in way)}"/></vehicle>')
        self.cars = len(lines)
        self.file = HERE / f'{place}-{seed}-{cars_per_hour}-{os.getpid()}.rou.xml'
        self.file.write_text(f'<routes>\n<vType id="DEFAULT_VEHTYPE" sigma="0.5" impatience="{PUSH}"/>\n' + '\n'.join(lines) + '\n</routes>\n')

    def read(self, net):
        self.edges = net.getEdges()
        self.name = [e.getID() for e in self.edges]
        self.number = {name: k for k, name in enumerate(self.name)}
        self.border = border(self.place)
        self.doors = [k for k, e in enumerate(self.edges) if not e.getOutgoing() and self.border(e.getToNode())]
        self.small = np.array(['residential' in (e.getType() or '') for e in self.edges])
        self.long = np.array([e.getLength() for e in self.edges])
        self.lanes = np.array([e.getLaneNumber() for e in self.edges])
        self.free = np.array([e.getLength() / e.getSpeed() for e in self.edges])
        most = max(len(e.getOutgoing()) for e in self.edges)
        nowhere = len(self.edges)
        self.after, self.lost = np.full((nowhere, most), nowhere), np.full((nowhere, most), 1e6)
        for k, e in enumerate(self.edges):
            for t, (to, links) in enumerate(e.getOutgoing().items()):
                self.after[k, t] = self.number[to.getID()]
                self.lost[k, t] = min(TURNS.get(link.getDirection(), 0) for link in links)
        self.far_away = np.full((nowhere + 1, len(self.doors)), 1e6)
        self.far_away[self.doors, range(len(self.doors))] = 0

    # The signs: each crossroad only hears its neighbours

    def ask(self, told, cost):
        ways = told[self.after] + self.lost[:, :, None]
        new = np.minimum(np.vstack([cost[:, None] + ways.min(1), self.far_away[-1:]]), 1e6)
        new[self.doors] = self.far_away[self.doors]
        return new, ways.argmin(1)

    def settle(self, cost):
        told = self.far_away
        while True:
            new, turn = self.ask(told, cost)
            if np.array_equal(new, told):
                return new, turn
            told = new

    def path(self, turn, k, door):
        way = [k]
        while k != self.doors[door]:
            k = self.after[k, turn[k, door]]
            if k == len(self.edges) or len(way) > 150:
                return None
            way.append(k)
        return way

    # One hour

    def start(self):
        try:
            libsumo.close()
        except Exception:
            pass
        libsumo.start([sumolib.checkBinary('sumo'), '-n', str(build(self.place)), '-r', str(self.file), '--seed', str(self.seed % 2**31), '--no-step-log', '--no-warnings',
                       '--time-to-teleport', str(STUCK), '--step-length', '1'])
        self.second, self.spent, self.lifted = 0, 0.0, 0
        self.on = [set() for _ in self.edges]
        self.crowd = np.zeros(len(self.edges))
        self.told = self.usual
        self.in_small = 0.0
        self.guide()
        return self

    def guide(self):
        fresh = []
        for k, road in enumerate(self.name):
            now = set(libsumo.edge.getLastStepVehicleIDs(road))
            fresh.append(now - self.on[k])
            self.on[k] = now
        self.in_small += sum(len(cars) * self.long[k] for k, cars in enumerate(fresh) if self.small[k])
        self.crowd += .5 * (np.array([len(cars) for cars in self.on]) - self.crowd)
        signs = live = None
        if self.follow:
            for _ in range(ROUNDS):
                self.told, signs = self.ask(self.told, self.free + CARE * self.crowd / self.lanes)
        if self.phones:
            if self.second % 10 == 0:
                self.map = self.settle(np.array([min(900, libsumo.edge.getTraveltime(road)) for road in self.name]))[1]
            live = self.map
        for k, cars in enumerate(fresh):
            for car in cars:
                door, luck = self.heads[car]
                turn = live if luck < self.phones else signs if luck < self.phones + self.follow else None
                way = self.path(turn, k, door) if turn is not None else None
                if way and len(way) > 1:
                    libsumo.vehicle.setRoute(car, [self.name[r] for r in way])

    def step(self):
        for _ in range(STEP):
            libsumo.simulationStep()
            self.spent += libsumo.vehicle.getIDCount() + len(libsumo.simulation.getPendingVehicles())
            self.lifted += libsumo.simulation.getStartingTeleportNumber()
        self.second += STEP
        self.guide()
        return self.second >= HOUR

    def result(self):
        """Average time that a car spends to cross the neighbourhood, waiting to enter it included."""
        return self.spent / max(1, self.cars)

    def small_streets(self):
        """Metres that a car drives in small streets, on average."""
        return self.in_small / max(1, self.cars)


FIRST = 13_000_000              # hours that nothing else uses
CASES = {'busy': 3400, 'quiet': 2000}
METHODS = {'usual_way': {}, 'phones_30': {'phones': .3}, 'phones_30_signs_35': {'phones': .3, 'follow': .35}, 'phones_100': {'phones': 1}, 'signs_100': {'follow': 1}}
PAIRS = [('phones_30', 'usual_way'), ('phones_30_signs_35', 'phones_30'), ('signs_100', 'phones_100'), ('phones_30_signs_35', 'phones_100')]


def hour(task):
    method, seed, case = task
    street = Street(seed, cars_per_hour=CASES[case], **METHODS[method]).start()
    while not street.step():
        pass
    street.file.unlink()
    return street.result(), street.small_streets(), street.lifted / street.cars


def main(folder, hours, case):
    build('maarif')
    with mp.get_context('spawn').Pool() as pool:
        both = np.array(pool.map(hour, [(m, FIRST + s, case) for m in METHODS for s in range(hours)], chunksize=1)).reshape(len(METHODS), 1, hours, 3)
    times, small, lifted = ({m: both[k, ..., what] for k, m in enumerate(METHODS)} for what in range(3))
    report = {'hours': hours, 'cars_per_hour': CASES[case], 'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()},
              'metres_in_small_streets': {m: round(float(t.mean())) for m, t in small.items()},
              'cars_stuck_percent': {m: round(100 * float(t.mean()), 1) for m, t in lifted.items()}}
    for one, other in PAIRS:
        gain = 100 * (1 - times[one] / times[other])
        report[f'{one}_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
    print(case, json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / f'street-{case}.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
