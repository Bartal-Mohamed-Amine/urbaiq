"""One hour of traffic, different for every number. Rush hours lean to one side, and waves of cars arrive together."""
import math
import random

from .city import HERE, SIDE, build, gates, paths

HOUR = 3600
SIDES = ('west', 'east', 'south', 'north')
OPPOSITE = {'west': 'east', 'east': 'west', 'south': 'north', 'north': 'south'}


def write(seed, cars_per_hour=None):
    """Write the cars of one hour, and return the file with their number."""
    file = HERE / f'traffic{SIDE}-{seed}-{cars_per_hour}.rou.xml'
    rng = random.Random(f'traffic {seed}')
    level = cars_per_hour or rng.uniform(3000, 6500) * SIDE / 4      # as many cars for each gate, in any size of city
    main, peak = rng.choice(SIDES), rng.uniform(900, 2700)
    lean = rng.uniform(.25, .55)                    # share of cars that follow the rush
    waves = rng.uniform(0, .8)                      # how much the cars arrive in groups
    period, phase = rng.uniform(80, 160), rng.uniform(0, 100)
    doors, lines, second = gates(), [], 0.0
    favourite = {way: rng.choices(range(SIDE), [1] * (SIDE - 1) + [3])[0] for way in SIDES}
    top = level / HOUR * 1.5 * (1 + waves)
    while True:
        second += rng.expovariate(top)
        if second >= HOUR:
            break
        rush = .75 + .7 * math.exp(-((second - peak) / 700) ** 2)
        wave = 1 + waves * math.sin(2 * math.pi * (second + phase) / period)
        if rng.random() > level / HOUR * min(rush, 1.5) * wave / top:
            continue
        if rng.random() < lean:
            start, end = main, OPPOSITE[main]
            enter = doors[start, 'in'][favourite[start]] if rng.random() < .4 else rng.choice(doors[start, 'in'])
        else:
            start, end = rng.sample(SIDES, 2)
            enter = rng.choice(doors[start, 'in'])
        way = rng.choice(paths(enter, rng.choice(doors[end, 'out'])))
        lines.append(f'<vehicle id="{len(lines)}" depart="{second:.1f}" departLane="best" departSpeed="max"><route edges="{way}"/></vehicle>')
    if not file.exists():
        build()
        file.write_text('<routes>\n<vType id="DEFAULT_VEHTYPE" sigma="0.5"/>\n' + '\n'.join(lines) + '\n</routes>\n')
    return file, len(lines)
