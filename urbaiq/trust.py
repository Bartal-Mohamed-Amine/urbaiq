"""Cameras that lie: who notices, how fast, and what does it save?

    python -m urbaiq.trust results 60
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np

from .compare import interval
from .eyes import CheckedAlone, Watchful
from .usual import MaxPressure, SafeMaxPressure
from .world import STEP, World

FIRST = 4_000_000               # hours that nothing else uses
FAULTS = {'no fault': {}, '2 frozen cameras': {'frozen': 2}, '4 roads wrongly shown empty': {'empty': 4}}
METHODS = {'max_pressure': MaxPressure, 'safety_timer': SafeMaxPressure, 'checked_alone': CheckedAlone, 'checked_by_neighbours': Watchful}


def hour(task):
    """Seconds per car, faults found, seconds to find them, and hours of false alarm."""
    method, seed, fault = task
    act, world = METHODS[method](), World(seed, **FAULTS[fault]).start()
    bad = world.freezes | world.empties.any(1)
    found, false, done = np.full(world.count, np.nan), 0, False
    while not done:
        choice = act(world)
        late = world.second >= world.fault_at
        found = np.where(world.blind & np.isnan(found) & late, world.second - world.fault_at, found)
        false += (world.blind & ~(bad & late)).sum() * STEP / 3600
        done = world.step(choice)
    times = found[bad & ~np.isnan(found)]
    return world.result(), len(times), times.sum(), false


def main(folder, hours):
    report = {'hours': hours}
    with mp.get_context('spawn').Pool() as pool:
        for fault, what in FAULTS.items():
            tasks = [(m, FIRST + s, fault) for m in METHODS for s in range(hours)]
            all_ = dict(zip(METHODS, np.array(pool.map(hour, tasks, chunksize=1)).reshape(len(METHODS), hours, 4)))
            line = {'seconds_per_car': {m: round(float(x[:, 0].mean()), 1) for m, x in all_.items()},
                    'false_alarm_hours_per_hour': {m: round(float(x[:, 3].mean()), 3) for m, x in all_.items()}}
            if what:
                total = sum(what.values()) * hours
                line['faults_found_percent'] = {m: round(100 * float(x[:, 1].sum()) / total) for m, x in all_.items()}
                line['seconds_to_find'] = {m: round(float(x[:, 2].sum() / x[:, 1].sum())) if x[:, 1].sum() else None for m, x in all_.items()}
            ours = all_['checked_by_neighbours'][:, 0]
            for other in ('max_pressure', 'safety_timer', 'checked_alone'):
                gain = 100 * (1 - ours / all_[other][:, 0])[None]
                line[f'better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
            report[fault] = line
            print(fault, json.dumps(line), flush=True)
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'trust.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
