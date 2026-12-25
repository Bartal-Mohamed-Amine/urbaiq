"""Protect the roads that are about to block the others.

A full road is worse than a slow one: its queue reaches the crossroad behind it, and stops cars that go somewhere else.
So no light sends cars into a road that is almost full.

    python -m urbaiq.protect results 100
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import libsumo
import numpy as np

from .compare import interval
from .plan import SOME, PlanWorld
from .usual import MaxPressure
from .world import SERVES

ALMOST = .85                    # part of a road that may be filled
CAR = 7.5                       # metres of road for each car that waits


class Protect(MaxPressure):
    """Max pressure, but a road that is almost full closes its door."""

    def full(self, world):
        """For each crossroad and side: is the road that comes from there almost full? Its neighbour counts what it sends, so it knows."""
        cars = np.array([len(world.on[r]) + libsumo.edge.getLastStepVehicleNumber(r + 'n') for r in world.enters])
        room = np.array([2 * world.size[r] / CAR for r in world.enters])
        return (cars > ALMOST * room).reshape(world.count, 4)

    def scores(self, world):
        closed, shut = self.full(world), np.zeros((world.count, 8))
        for i in range(world.count):
            for side in range(4):
                for queue, turn in ((2 * side, 2), (2 * side + 1, 1)):         # straight on, left
                    j = world.neighbour[i][(side + turn) % 4]
                    if j >= 0 and closed[j, (side + turn + 2) % 4] and world.seen[i, queue]:
                        shut[i, queue] = 1000
        return super().scores(world) - np.stack([shut[:, a] + shut[:, b] for a, b in SERVES], axis=1)


FIRST = 12_000_000              # hours and cities that nothing else uses
METHODS = {'max_pressure': MaxPressure, 'protect': Protect}


def hour(task):
    method, seed = task
    lights, world = METHODS[method](), PlanWorld(seed, city=seed, cars_per_hour=11000, **SOME).start()
    while not world.step(lights(world)):
        pass
    return world.result()


def main(folder, hours):
    with mp.get_context('spawn').Pool() as pool:
        times = dict(zip(METHODS, np.array(pool.map(hour, [(m, FIRST + s) for m in METHODS for s in range(hours)], chunksize=1)).reshape(len(METHODS), 1, hours)))
    gain = 100 * (1 - times['protect'] / times['max_pressure'])
    report = {'hours': hours, 'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()},
              'protect_better_than_max_pressure_percent': {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}}
    print(json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'protect.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
