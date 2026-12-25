"""The city: a grid of 16 intersections, and the traffic that crosses it."""
import heapq
import os
import random
import subprocess
from functools import lru_cache
from pathlib import Path

import sumo
import sumolib

os.environ.setdefault('SUMO_HOME', sumo.SUMO_HOME)
SIDE = int(os.environ.get('URBAIQ_SIDE', 4))     # intersections on each side
ROAD = 250          # metres between two intersections
HERE = Path(os.environ.get('URBAIQ_CACHE', Path(__file__).parent.parent / 'cache'))
NET = HERE / f'city{SIDE}.net.xml'


def build():
    """Two lanes each way, with a short extra lane for turning left. Built once."""
    if NET.exists():
        return NET
    HERE.mkdir(parents=True, exist_ok=True)
    draft = HERE / f'draft{os.getpid()}.net.xml'
    subprocess.run([sumolib.checkBinary('netgenerate'), '--grid', '--grid.number', str(SIDE), '--grid.length', str(ROAD), '--grid.attach-length', str(ROAD),
                    '--default.lanenumber', '2', '--turn-lanes', '1', '--turn-lanes.length', '80', '--default.speed', '13.9', '--default-junction-type', 'traffic_light',
                    '--no-turnarounds', 'true', '--tls.left-green.time', '6', '--output-file', str(draft)], check=True, capture_output=True)
    draft.replace(NET)
    return NET


@lru_cache(maxsize=1)
def network():
    return sumolib.net.readNet(str(build()))


@lru_cache(maxsize=1)
def gates():
    """Roads where cars enter and leave, by side of the city."""
    result = {}
    for edge in network().getEdges():
        for node, kind in ((edge.getFromNode(), 'in'), (edge.getToNode(), 'out')):
            if node.getType() == 'dead_end':
                result.setdefault((side(node), kind), []).append(edge.getID())
    return result


def side(node):
    x, y = node.getCoord()
    (left, bottom), (right, top) = network().getBBoxXY()
    return min((x - left, 'west'), (right - x, 'east'), (y - bottom, 'south'), (top - y, 'north'))[1]


@lru_cache(maxsize=None)
def paths(start, end, count=4):
    """A few short ways between two roads: drivers do not all take the same one."""
    net, rng, found = network(), random.Random(f'{start}{end}'), set()
    for _ in range(count):
        cost = {}
        weight = lambda edge: cost.setdefault(edge, edge.getLength() * (1 + .15 * rng.random()))
        # A small search with random road lengths
        queue, seen = [(0, 0, [net.getEdge(start)])], set()
        while queue:
            total, _, way = heapq.heappop(queue)
            last = way[-1]
            if last.getID() == end:
                found.add(' '.join(e.getID() for e in way))
                break
            if last in seen:
                continue
            seen.add(last)
            for following in last.getOutgoing():
                heapq.heappush(queue, (total + weight(following), rng.random(), way + [following]))
    return sorted(found)
