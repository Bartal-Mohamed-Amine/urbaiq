"""The city follows its own plan.

The signs send cars to a road, and the road opens a lane for them. A crossroad that is full asks its drivers
to go around the block instead of turning left, because a left turn stops everybody else.

    python -m urbaiq.plan results 100 busy
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import libsumo
import numpy as np

from .compare import interval
from .signs import SignWorld
from .tides import best
from .usual import MaxPressure
from .world import STEP

WINDOW, MARGIN = 180, .03       # seconds of memory for the lanes, and how much better a change must be
CALM, PRICE, MOST = 20, 2, 60   # cars that wait at a crossroad before left turns cost more, seconds for each one after, and the most


class PlanWorld(SignWorld):
    """Signs, lanes that change direction, and fewer left turns. Each part can be used without the others."""

    def __init__(self, seed, lanes=False, around=False, **options):
        super().__init__(seed, **options)
        self.lanes_move, self.around = lanes, around

    def start(self):
        self.out = {road: set() for road in self.all[self.inside:]}     # the roads that leave the city
        self.flow = np.zeros(len(self.all))                             # cars per hour that enter each road
        self.jam = np.zeros(self.count)                                 # cars that wait at each crossroad
        return super().start()

    def think(self, fresh):
        came = np.zeros(len(self.all))
        for road, cars in fresh.items():
            came[self.number[road]] = len(cars)
        for road, before in self.out.items():
            now = set(libsumo.edge.getLastStepVehicleIDs(road))
            came[self.number[road]], self.out[road] = len(now - before), now
        self.flow += STEP / WINDOW * (came * 3600 / STEP - self.flow)
        self.jam += .05 * (self.stopped.sum(1) - self.jam)
        if self.lanes_move and self.second % 30 == 0 and self.second >= 300:
            self.share_lanes()

    def share_lanes(self):
        """Each road compares the time lost with 3 + 1, 2 + 2 and 1 + 3 lanes."""
        need = self.flow.copy()
        for road, (i, side) in self.enters.items():
            need[self.number[road]] += 60 * self.stopped[i, 2 * side]
        for (a, b), now in self.wish.items():
            cost = best(need[self.number[a]], need[self.number[b]])
            to = min(cost, key=cost.get)
            if cost[to] < (1 - MARGIN) * cost[now]:
                self.lend(a, b, to)

    def crowd(self):
        lanes = np.full(len(self.all), 2)
        for (a, b), to in self.pairs.items():
            lanes[self.number[a]] += to
            lanes[self.number[b]] -= to
        return self.count_of * 2 / lanes[:self.inside]

    def detour(self):
        if not self.around:
            return 0
        price = np.clip(PRICE * (self.jam - CALM), 0, MOST)
        return np.array([price[i] for i, _ in self.enters.values()])


FIRST = 10_000_000              # hours and cities that nothing else uses
CASES = {'busy': None, 'full': 11000, 'quiet': 5000}
SOME = {'phones': .3, 'follow': .35}
METHODS = {'phones_only': {'phones': .3}, 'signs': SOME, 'lanes': {'phones': .3, 'lanes': True}, 'signs_and_lanes': {**SOME, 'lanes': True},
           'everything': {**SOME, 'lanes': True, 'around': True}}
PAIRS = [('signs_and_lanes', 'signs'), ('signs_and_lanes', 'lanes'), ('everything', 'signs_and_lanes'), ('everything', 'phones_only')]


def hour(task):
    method, seed, case = task
    lights, world = MaxPressure(), PlanWorld(seed, city=seed, cars_per_hour=CASES[case], **METHODS[method]).start()
    while not world.step(lights(world)):
        pass
    return world.result()


def main(folder, hours, case):
    with mp.get_context('spawn').Pool() as pool:
        times = dict(zip(METHODS, np.array(pool.map(hour, [(m, FIRST + s, case) for m in METHODS for s in range(hours)], chunksize=1)).reshape(len(METHODS), 1, hours)))
    report = {'hours': hours, 'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()}}
    for one, other in PAIRS:
        gain = 100 * (1 - times[one] / times[other])
        report[f'{one}_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
    print(case, json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / f'plan-{case}.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
