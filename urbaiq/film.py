"""Record the same hour twice, for the public page: two cameras freeze, and only one city lets the neighbours check.

    python -m urbaiq.film 603002
"""
import base64
import json
import sys
from pathlib import Path

import numpy as np

import libsumo

from .city import network
from .eyes import Watchful
from .usual import SafeMaxPressure
from .world import World

FROM, UNTIL = 540, 1800


def record(method, seed):
    world, act = World(seed, frozen=2).start(), method()
    frames, caught, number = [], {}, {}
    while world.second < UNTIL:
        choice = act(world)
        for i in np.flatnonzero(world.blind):
            caught.setdefault(world.names[i], world.second)
        if world.second >= FROM:
            rows = []
            for car in libsumo.vehicle.getIDList():
                x, y = libsumo.vehicle.getPosition(car)
                stopped = libsumo.vehicle.getSpeed(car) < .1
                rows.append((number.setdefault(car, len(number)), round(x * 2), round(y * 2) | (0x8000 if stopped else 0)))
            frames.append(np.array(rows, '<u2').reshape(-1, 3))
        world.step(choice)
    return {'counts': [len(f) for f in frames], 'cars': base64.b64encode(np.concatenate(frames).tobytes()).decode(), 'caught': caught,
            'frozen': [name for name, bad in zip(world.names, world.freezes) if bad]}


def main(seed):
    (left, bottom), (right, top) = network().getBBoxXY()
    film = {'from': FROM, 'step': 5, 'fault_at': 600, 'size': [right - left, top - bottom], 'origin': [left, bottom],
            'lights': {t.getID(): [round(c, 1) for c in network().getNode(t.getID()).getCoord()] for t in network().getTrafficLights()},
            'cities': {'alone': record(SafeMaxPressure, seed), 'neighbours': record(Watchful, seed)}}
    file = Path(__file__).parent.parent / 'docs/film.json'
    file.write_text(json.dumps(film, separators=(',', ':')))
    print(file.stat().st_size // 1000, 'kB', {k: (c['frozen'], c['caught'], max(c['counts'])) for k, c in film['cities'].items()})


if __name__ == '__main__':
    main(int(sys.argv[1]))
