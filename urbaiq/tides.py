"""Who gets the lane in the middle? The roads of a row count their cars and decide together.

    python -m urbaiq.tides results 60 usual
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .city import SIDE
from .compare import interval
from .eyes import NeighbourEyes
from .lanes import DayWorld, name
from .world import STEP

LANE = 400                      # cars per hour that one lane passes easily, with its share of green light


def rows():
    """The roads that cross the city, row by row: (eastward, westward)."""
    return [[(name(x, y) + name(x + 1, y), name(x + 1, y) + name(x, y)) for x in range(-1, SIDE)] for y in range(SIDE)]


def delay(cars, lanes):
    """Time lost by all these cars together. The usual curve of road engineers (BPR, 1964): it climbs fast when a road is full."""
    return cars * (1 + .15 * (cars / (LANE * lanes)) ** 4)


def best(east, west):
    """The lanes that cost the least time: 1 is 3 + 1 for the east, 0 is 2 + 2, -1 is 1 + 3 for the west."""
    return {to: delay(east, 2 + to) + delay(west, 2 - to) for to in (0, 1, -1)}


class Fixed:
    """Two lanes each way, all day."""

    def __call__(self, world):
        pass

    def ask(self, world, roads, to):
        for east, west in roads:
            pair = tuple(sorted((east, west)))
            world.lend(*pair, to if pair[0] == east else -to)


class Clock(Fixed):
    """What cities do: the lane changes at the same time every day."""

    def __init__(self, hours=((900, 1), (3300, 0), (4200, -1), (6900, 0))):
        self.hours = dict(hours)

    def __call__(self, world):
        if world.second in self.hours:
            for roads in rows():
                self.ask(world, roads, self.hours[world.second])


class Together(Fixed):
    """The intersections of a row share what they count. A blind one is silent, and the others decide for it."""

    def __init__(self, window=180, margin=.03, every=30, first=300):
        self.fade, self.margin, self.every, self.first = STEP / window, margin, every, first
        self.groups = self.group()
        self.now = [0] * len(self.groups)
        self.flow = np.full((len(self.groups), 2), np.nan)
        self.place = None

    def group(self):
        return rows()

    def count(self, world, road):
        """Cars per hour on a road, and one more per minute for each car that stands still. None when nobody sees."""
        if road not in self.place or world.blind[self.place[road][0]]:
            return None
        i, side = self.place[road]
        return world.met[i, side] * 3600 / STEP + 60 * world.stopped_seen[i, 2 * side:2 * side + 2].sum()

    def __call__(self, world):
        if self.place is None:
            self.place = {world.far[i][side]: (i, side) for i in range(world.count) for side in range(4)}
        for g, roads in enumerate(self.groups):
            for way in (0, 1):
                heard = [n for n in (self.count(world, pair[way]) for pair in roads) if n is not None]
                if heard:
                    before = self.flow[g, way]
                    self.flow[g, way] = np.mean(heard) if np.isnan(before) else before + self.fade * (np.mean(heard) - before)
        if world.second % self.every or world.second < self.first:
            return
        for g, roads in enumerate(self.groups):
            if np.isnan(self.flow[g]).any():
                continue
            cost = best(*self.flow[g])
            to = min(cost, key=cost.get)
            if to != self.now[g] and cost[to] < (1 - self.margin) * cost[self.now[g]]:
                self.now[g] = to
                self.ask(world, roads, to)


class Alone(Together):
    """The same rule, but each road decides for itself, with the cameras at its two ends."""

    def group(self):
        return [[pair] for row in rows() for pair in row]


FIRST = 8_000_000               # days that nothing else uses
CASES = {'usual': {}, 'quiet': {'kind': 'quiet'}, 'late': {'kind': 'late'}, 'reversed': {'kind': 'reversed'}, 'broken': {'broken': 6}}
METHODS = {'fixed': Fixed, 'clock': Clock, 'alone': Alone, 'together': Together}


def one_day(task):
    method, seed, case = task
    lanes, lights, world = METHODS[method](), NeighbourEyes(), DayWorld(seed, **CASES[case]).start()
    done = False
    while not done:
        lanes(world)
        done = world.step(lights(world))
    return world.result(), world.flips


def main(folder, days, case):
    with mp.get_context('spawn').Pool() as pool:
        both = np.array(pool.map(one_day, [(m, FIRST + s, case) for m in METHODS for s in range(days)], chunksize=1)).reshape(len(METHODS), 1, days, 2)
    times = dict(zip(METHODS, both[..., 0]))
    report = {'days': days, 'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()},
              'lanes_lent_per_day': {m: round(float(b[..., 1].mean()), 1) for m, b in zip(METHODS, both)}}
    for other in ('fixed', 'clock', 'alone'):
        gain = 100 * (1 - times['together'] / times[other])
        report[f'together_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'days_won': round(100 * float((gain > 0).mean()))}
    print(case, json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / f'tides-{case}.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
