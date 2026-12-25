"""Messages that never arrive.

A message that says "three cars since the last message" is gone for ever when it is lost. A message that says
"1,482 cars since this morning" repairs all the ones before it. Same size, same network.

    python -m urbaiq.lost results 100
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .compare import interval
from .district import District
from .world import World

FIRST = 7_000_000               # hours that nothing else uses
BROKEN = 8
CASES = {'all_arrive': (0, False), 'counts_30': (.3, False), 'counts_60': (.6, False), 'totals_30': (.3, True), 'totals_60': (.6, True)}


class Lossy(District):
    """The same city, but each message is lost with some probability."""

    def __init__(self, lost=0, totals=False, seed=0, **options):
        super().__init__(**options)
        self.lost, self.totals, self.rng, self.owed = lost, totals, np.random.default_rng([seed, 55]), 0

    def receive(self, news):
        arrives = self.rng.random(news.shape) >= self.lost
        if self.totals:                         # the difference between two totals holds everything since the last one received
            news = news + self.owed
            self.owed = news * ~arrives
        return news * arrives

    def __call__(self, world):
        sent, met = world.sent, world.met
        heard = self.receive(np.stack([sent[0], met]))
        world.sent, world.met = np.concatenate([heard[:1], sent[1:]]), heard[1]
        try:
            return super().__call__(world)
        finally:
            world.sent, world.met = sent, met


def hour(task):
    case, seed = task
    lost, totals = CASES[case]
    act, world = Lossy(lost, totals, seed), World(seed, BROKEN).start()
    while not world.step(act(world)):
        pass
    return world.result()


def main(folder, hours):
    with mp.get_context('spawn').Pool() as pool:
        tasks = [(case, FIRST + s) for case in CASES for s in range(hours)]
        times = dict(zip(CASES, np.array(pool.map(hour, tasks, chunksize=1)).reshape(len(CASES), 1, hours)))
    report = {'hours': hours, 'broken': BROKEN, 'seconds_per_car': {c: round(float(t.mean()), 1) for c, t in times.items()}}
    pairs = [(c, 'all_arrive') for c in list(CASES)[1:]] + [('totals_60', 'counts_60'), ('totals_30', 'counts_30')]
    for case, other in pairs:
        gain = 100 * (1 - times[case] / times[other])
        report[f'{case}_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain)}
    print(json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'lost.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
