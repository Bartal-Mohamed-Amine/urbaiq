"""A silent district, solved from its borders.

Level 2 asks the neighbours. But when a whole district is silent, the intersections inside have nobody to ask.
Cars do not vanish, so every road that nobody sees still obeys one equation:

    cars that enter the road = straight share x cars from across + left share x cars from one side + right share x cars from the other

Together with what the borders count, this is a linear system. We solve it, and every road gets its flow.
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .compare import interval
from .eyes import USUAL, USUAL_LEFT, CoveredEars, NeighbourEyes
from .usual import MaxPressure
from .world import STEP, World

# Cars that leave by a side came from: across (straight), one side (left turn), or the other (right turn)
SHARES = {2: .6, 1: .2, 3: .2}
INSIDE, GATE = 3, 1             # how much we trust the equation of a hidden road, and our usual flow for a road from outside


def equations(world, blind, came=None, went=None):
    """The system for the silent intersections: matrix, right side, and for each line if it is only a habit, not a fact.

    The unknowns are the flows on the four roads that enter each silent intersection.
    """
    place = {road: k for k, road in enumerate((i, side) for i in np.flatnonzero(blind) for side in range(4))}
    lines, values, habit = [], [], []

    def leaving(i, side):
        line = np.zeros(len(place))
        for turn, share in SHARES.items():
            line[place[i, (side - turn) % 4]] += share
        return line

    for (i, side), k in place.items():
        j, this = world.neighbour[i][side], np.eye(len(place))[k]
        if j < 0:                                           # from outside the city: nobody counts
            lines.append(GATE * this)
            values.append(GATE * USUAL * STEP)
            habit.append(True)
        elif blind[j]:                                      # a road between two silent intersections
            lines.append(INSIDE * (this - leaving(j, (side + 2) % 4)))
            values.append(0)
            habit.append(False)
        else:                                               # a border: the neighbour counts both ways
            lines += [this, leaving(i, side)]
            values += [came[i, side], went[i, side]] if came is not None else [0, 0]
            habit += [False, False]
    return place, np.array(lines), np.array(values), np.array(habit)


def solvable(world, blind):
    """Can every hidden flow be found from the borders alone, without any habit? True when the equations have a single solution."""
    place, lines, _, habit = equations(world, blind)
    return np.linalg.matrix_rank(lines[~habit]) == len(place)


def echo(world, blind):
    """How much a counting error at the borders grows inside the district, in the worst case. Infinite when it cannot be solved."""
    if not solvable(world, blind):
        return float('inf')
    _, lines, _, habit = equations(world, blind)
    return float(1 / np.linalg.svd(lines[~habit], compute_uv=False)[-1])


class District(NeighbourEyes):
    """Level 2, and the roads that nobody tells about get their flow from the equations."""

    def __init__(self, memory_of_flow=60, every=30, **options):
        super().__init__(**options)
        self.slow, self.every = 1 / memory_of_flow, every
        self.came = None

    def usual(self, world):
        if self.came is None:
            self.came, self.went = (np.full((world.count, 4), USUAL * STEP) for _ in range(2))
            self.solved = np.full((world.count, 4), USUAL * STEP)
        for i in np.flatnonzero(world.blind):
            for side in range(4):
                if self.hears(world, i, side):
                    out = world.met[world.neighbour[i][side], (side + 2) % 4]
                    self.came[i, side] += self.slow * (world.sent[0, i, side] - self.came[i, side])
                    self.went[i, side] += self.slow * (out - self.went[i, side])
        if world.second % self.every == 0 and world.blind.any():
            place, lines, values, _ = equations(world, world.blind, self.came, self.went)
            flows = np.maximum(.05, np.linalg.lstsq(lines, values, rcond=None)[0])
            for road, k in place.items():
                self.solved[road] = flows[k]
        return super().usual(world)

    def listen(self, world, i):
        super().listen(world, i)
        for side in range(4):
            if not self.hears(world, i, side):
                self.come[i, side] = self.solved[i, side]
                if not self.hears(world, i, (side + 1) % 4):
                    self.left[i, side] = USUAL_LEFT * self.come[i, side]


FIRST = 6_000_000               # hours that nothing else uses
CASES = {'a silent district of 4': {'dark': 2}, '8 broken at random': {'broken': 8}}
METHODS = {'usual_backup': MaxPressure, 'covered_ears': CoveredEars, 'neighbour_eyes': NeighbourEyes, 'district': District}


def hour(task):
    method, seed, case = task
    act, world = METHODS[method](), World(seed, **CASES[case]).start()
    while not world.step(act(world)):
        pass
    return world.result()


def main(folder, hours):
    report = {'hours': hours}
    with mp.get_context('spawn').Pool() as pool:
        for case in CASES:
            tasks = [(m, FIRST + s, case) for m in METHODS for s in range(hours)]
            times = dict(zip(METHODS, np.array(pool.map(hour, tasks, chunksize=1)).reshape(len(METHODS), 1, hours)))
            line = {'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()}}
            for other in ('usual_backup', 'covered_ears', 'neighbour_eyes'):
                gain = 100 * (1 - times['district'] / times[other])
                line[f'better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
            report[case] = line
            print(case, json.dumps(line), flush=True)
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'district.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
