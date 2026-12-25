"""Signs that show the past.

A real sign is often some minutes late. If everybody follows it, everybody goes to the road that WAS empty.
Two answers from mathematics:

Say less (information design): when several turns are almost as good, the sign names them all, and drivers spread by themselves.
The crowd (mean field games): where drivers go depends on the crowd, and the crowd is made of drivers. The city looks for
a plan that is still good once everybody follows it.

    python -m urbaiq.late results 100
"""
import json
import multiprocessing as mp
import sys
from pathlib import Path

import libsumo
import numpy as np

from .compare import interval
from .plan import PlanWorld
from .signs import BAY, CARE, LIGHT, LOSES
from .usual import MaxPressure
from .world import STEP

ALIKE = 40                      # seconds: turns that lose less than this are all named by the sign
TICK, AHEAD, ROUNDS = 10., 60, 4        # the crowd is imagined every 10 seconds, 10 minutes ahead, and 4 times in a row
PASSES = .19                    # cars per second that leave a road with two lanes, once the lights are counted
TRAVEL = 4                      # seconds lost at each crossroad, even an empty one


class LateWorld(PlanWorld):
    """say: 'one' names the best turn, 'less' names all the good ones, 'crowd' names the best turn of the imagined crowd."""

    def __init__(self, seed, late=0, say='one', **options):
        super().__init__(seed, **options)
        self.late, self.say = late, say

    def start(self):
        size = (len(self.all), len(self.doors))
        self.pool = np.zeros(size)                                      # cars on each road, by the exit they probably want
        self.leave = np.ones(size[1])                                   # how many cars were seen at each exit
        self.enter = np.zeros(self.inside)                              # cars per second that come from outside
        self.came_from, self.diary, self.dice = {}, [], np.random.default_rng([self.seed, 91])
        self.future = None
        return super().start()

    # What the city knows, without knowing any driver

    def think(self, fresh):
        super().think(fresh)
        self.guess(fresh)
        left = np.array([BAY * self.stopped[i, 2 * side + 1] for i, side in self.enters.values()])
        self.diary.append((self.told, self.free + LIGHT + CARE * self.crowd(), left, self.pool.copy(), self.enter.copy(), self.leave / self.leave.sum()))
        told, cost, left, pool, enter, leave = self.diary[max(0, len(self.diary) - 1 - self.late // STEP)]
        if self.say == 'crowd':
            if self.second % 30 == 0 or self.future is None:
                self.ways = self.imagine(told, pool, enter, leave)
        else:
            ways = told[self.after] + LOSES[None, :, None]
            ways[:, 0] += left[:, None]
            self.ways = ways

    def guess(self, fresh):
        """Cameras count each turn. Who turns there probably wants an exit on that side: Bayes' rule."""
        gone = {road: self.out[road] for road in self.out}
        new = {**fresh, **{road: {c for c in cars if self.came_from.get(c) != self.number[road]} for road, cars in gone.items()}}
        outside = np.zeros(self.inside)
        for road, cars in new.items():
            k = self.number[road]
            for car in cars:
                before = self.came_from.get(car)
                self.came_from[car] = k
                if before is None:
                    outside[k] += 1
                    self.pool[k] += self.leave / self.leave.sum()
                    continue
                likely = self.pool[before] + 1e-6
                turn = np.flatnonzero(self.after[before] == k)              # empty when the simulator lifts a stuck car over a road
                if len(turn) and hasattr(self, 'ways'):
                    likely = likely * (.05 + (self.ways[before].argmin(0) == turn[0]))
                likely /= likely.sum()
                left = max(0, self.pool[before].sum() - 1)                  # exactly one car less
                rest = np.maximum(0, self.pool[before] - likely)
                self.pool[before] = rest * left / max(rest.sum(), 1e-9)
                self.pool[k] += likely
                if k >= self.inside:
                    self.pool[k] = 0
                    self.leave += self.far_away[k] == 0
        self.enter += STEP / 300 * (outside / STEP - self.enter)

    def imagine(self, told, pool, enter, leave):
        """Send the crowd along the signs, see where it waits, change the signs, and start again."""
        roads, steps = self.inside, AHEAD + 8
        trip = np.maximum(1, np.round((self.free + TRAVEL) / TICK)).astype(int)
        inner = self.after < roads
        come = enter[:, None] * leave[None] * TICK
        future = self.future if self.future is not None else np.repeat(told[None], steps, 0)
        wait = None
        for turn_of_play in range(ROUNDS):
            here, road_to, waits = pool[:roads].copy(), np.zeros((steps + 8, roads, pool.shape[1])), np.zeros((steps, roads))
            for t in range(AHEAD):                                      # forward: where the crowd is
                here += road_to[t] + come
                cars = here.sum(1)
                waits[t] = cars / PASSES
                go = here * np.minimum(1, PASSES * TICK / np.maximum(cars, 1e-9))[:, None]
                here -= go
                ways = future[min(t + 1, AHEAD - 1)][self.after] + LOSES[None, :, None]
                share = np.exp(-(ways - ways.min(1, keepdims=True)) / 4)
                moves = go[:, None] * share / share.sum(1, keepdims=True)
                there = np.zeros_like(here)
                np.add.at(there, self.after[inner], moves[inner])
                for d in np.unique(trip):
                    road_to[t + min(d, 8)][trip == d] += there[trip == d]
            waits[AHEAD:] = waits[AHEAD - 1]
            wait = waits if wait is None else wait + (waits - wait) / (turn_of_play + 1)
            future = np.repeat(told[None], steps, 0)                    # backward: how long each exit takes from there
            for t in range(steps - 2, -1, -1):
                then = np.minimum(steps - 1, t + np.maximum(1, np.round((self.free + TRAVEL + wait[t]) / TICK)).astype(int))
                ways = future[then[:, None], self.after] + LOSES[None, :, None]
                future[t, :roads] = np.minimum(1e6, (self.free + TRAVEL + wait[t])[:, None] + ways.min(1))
                future[t, roads:] = self.far_away[roads:]
        self.future = future
        return future[min(steps - 1, self.late // int(TICK) + 1)][self.after] + LOSES[None, :, None]

    # What the signs say

    def path(self, turn, road, door):
        if not hasattr(self, 'ways') or turn is self.plain or turn is getattr(self, 'map', None):
            return super().path(turn, road, door)
        best = self.ways.argmin(1)
        if self.say != 'less':
            return super().path(best, road, door)
        k, d = self.number[road], self.doors[door]
        good = np.flatnonzero(self.ways[k, :, d] < self.ways[k, :, d].min() + ALIKE)
        k = self.after[k, self.dice.choice(good)]
        rest = super().path(best, self.all[k], door)
        return [road] + rest if rest and rest[-1].endswith(door) else None


FIRST = 11_000_000              # hours and cities that nothing else uses
METHODS = {'on_time': {}, 'late': {'late': 300}, 'late_say_less': {'late': 300, 'say': 'less'}, 'late_crowd': {'late': 300, 'say': 'crowd'}}
PAIRS = [('late', 'on_time'), ('late_say_less', 'late'), ('late_crowd', 'late'), ('late_say_less', 'late_crowd')]


def hour(task):
    method, seed = task
    lights, world = MaxPressure(), LateWorld(seed, city=seed, follow=1, **METHODS[method]).start()
    while not world.step(lights(world)):
        pass
    return world.result()


def main(folder, hours):
    with mp.get_context('spawn').Pool() as pool:
        times = dict(zip(METHODS, np.array(pool.map(hour, [(m, FIRST + s) for m in METHODS for s in range(hours)], chunksize=1)).reshape(len(METHODS), 1, hours)))
    report = {'hours': hours, 'seconds_per_car': {m: round(float(t.mean()), 1) for m, t in times.items()}}
    for one, other in PAIRS:
        gain = 100 * (1 - times[one] / times[other])
        report[f'{one}_better_than_{other}_percent'] = {'mean': round(float(gain.mean()), 1), 'interval_95': interval(gain), 'hours_won': round(100 * float((gain > 0).mean()))}
    print(json.dumps(report, indent=1))
    Path(folder).mkdir(exist_ok=True)
    (Path(folder) / 'late.json').write_text(json.dumps(report, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
