"""Every method on the same hours of traffic, none of which was used for training.

    python -m urbaiq.compare results 30
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .mind import Trained
from .usual import Fixed, LongestQueue, MaxPressure
from .world import World

USUAL = {'fixed': Fixed, 'longest_queue': LongestQueue, 'max_pressure': MaxPressure}


CONDITIONS = {'all cameras work': 0, '4 of 16 broken': 4}


def hour(task):
    """Seconds per car, and cars standing still around the broken intersections."""
    method, seed, broken = task
    act, world, still, steps = USUAL[method]() if method in USUAL else Trained(method), World(seed, broken).start(), 0.0, 0
    done = False
    while not done:
        done = world.step(act(world))
        still += world.road_stopped()[world.blind].mean() if broken else 0
        steps += 1
    return world.result(), still / steps


def interval(gains, rounds=10_000):
    """95% interval of a mean gain. The tries are drawn again, and so are the hours: both could have been others."""
    rng, (tries, hours) = np.random.default_rng(0), gains.shape
    means = [gains[rng.integers(tries, size=tries)][:, rng.integers(hours, size=hours)].mean() for _ in range(rounds)]
    return [round(float(x), 1) for x in np.quantile(means, [.025, .975])]


def main(folder, hours, first=0):
    brains = sorted(Path(folder).glob('*.npz'))
    methods = [*USUAL, *map(str, brains)]
    report = {'hours': hours}
    with mp.get_context('spawn').Pool() as pool:
        for condition, broken in CONDITIONS.items():
            tasks = [(m, s, broken) for m in methods for s in range(first, first + hours)]
            both = np.array(pool.map(hour, tasks, chunksize=1)).reshape(len(methods), hours, 2)
            report[condition] = {'seconds_per_car': describe(methods, both[..., 0])}
            if broken:
                report[condition]['cars_still_at_broken'] = describe(methods, both[..., 1])
    print(json.dumps(report, indent=1))
    (Path(folder) / 'comparison.json').write_text(json.dumps(report, indent=1))


def describe(methods, values):
    names = [m if m in USUAL else Path(m).stem.split('-')[0] for m in methods]
    groups = {name: values[[n == name for n in names]] for name in dict.fromkeys(names)}
    result = {'mean': {name: round(float(rows.mean()), 1) for name, rows in groups.items()},
              'tries': {name: [round(float(x), 1) for x in rows.mean(1)] for name, rows in groups.items() if name not in USUAL}}
    for name, other in (('border', 'alone'), ('border', 'max_pressure'), ('alone', 'max_pressure')):
        if name in groups and other in groups:
            # The same number means the same training hours, so the tries are compared in pairs
            gain = 100 * (1 - groups[name] / groups[other])
            result[f'{name}_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
    return result


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 0)
