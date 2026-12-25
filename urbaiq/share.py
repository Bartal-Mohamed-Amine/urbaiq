"""Do the signs share the traffic well? Every hour is a new city.

    python -m urbaiq.share results 100 busy
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .compare import interval
from .signs import SignWorld
from .usual import MaxPressure

FIRST = 9_000_000               # hours and cities that nothing else uses
CASES = {'busy': None, 'quiet': 5000}
METHODS = {'closest_way': {}, 'phones_30': {'phones': .3}, 'phones_30_signs_35': {'phones': .3, 'follow': .35}, 'phones_100': {'phones': 1}, 'signs_100': {'follow': 1}}
PAIRS = [('phones_30_signs_35', 'phones_30'), ('phones_30_signs_35', 'closest_way'), ('signs_100', 'phones_100'), ('phones_30_signs_35', 'phones_100')]


def hour(task):
    method, seed, case = task
    lights, world = MaxPressure(), SignWorld(seed, city=seed, cars_per_hour=CASES[case], **METHODS[method]).start()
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
    (Path(folder) / f'share-{case}.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3])
