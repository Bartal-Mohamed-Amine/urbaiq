"""How well does the city resist when more and more cameras break?

    python -m urbaiq.resist results 60
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .compare import interval
from .eyes import CoveredEars, NeighbourEyes
from .usual import MaxPressure
from .world import World

FIRST = 3_000_000               # hours that nothing else uses
BROKEN = (0, 2, 4, 6, 8, 12)
METHODS = {'usual_backup': MaxPressure, 'covered_ears': CoveredEars, 'neighbour_eyes': NeighbourEyes}


def hour(task):
    method, seed, broken = task
    act, world = METHODS[method](), World(seed, broken).start()
    while not world.step(act(world)):
        pass
    return world.result()


def main(folder, hours):
    report = {'hours': hours, 'broken': {}}
    with mp.get_context('spawn').Pool() as pool:
        for broken in BROKEN:
            tasks = [(m, FIRST + s, broken) for m in METHODS for s in range(hours)]
            times = dict(zip(METHODS, np.array(pool.map(hour, tasks, chunksize=1)).reshape(len(METHODS), 1, hours)))
            line = {'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()}}
            for other in ('usual_backup', 'covered_ears'):
                gain = 100 * (1 - times['neighbour_eyes'] / times[other])
                line[f'better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
            report['broken'][broken] = line
            print(broken, json.dumps(line), flush=True)
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'resist.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
