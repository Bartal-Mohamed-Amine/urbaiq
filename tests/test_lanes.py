import libsumo
import numpy as np
import pytest

from urbaiq.eyes import NeighbourEyes
from urbaiq.lanes import MINE, YOURS, DayWorld, day
from urbaiq.tides import Alone, Clock, Fixed, Together, best, rows


@pytest.fixture
def world():
    return DayWorld(1, cars_per_hour=4000).start()


def run(world, lanes, until):
    lights = NeighbourEyes()
    while world.second < until:
        lanes(world)
        world.step(lights(world))
        yield


def test_the_same_day_is_always_the_same():
    assert day(3) == day(3)
    assert day(3, kind='reversed')[0] != day(3)[0]


def test_a_lane_never_has_cars_in_both_directions(world):
    """The most important test: two sides of a road must never be open on the same lane."""
    for _ in run(world, Clock(((300, 1), (700, -1), (1100, 0))), 1500):
        for pair in world.pairs:
            for one, other in (pair, pair[::-1]):
                assert world.nobody(one, YOURS) or world.nobody(other, MINE)
                open_to = [libsumo.lane.getAllowed(f'{road}_{lane}') != ('authority',) for road, lane in ((one, YOURS), (other, MINE))]
                assert not all(open_to)
    assert world.flips == 40 and not any(world.pairs.values())


def test_the_lane_goes_to_the_busy_side():
    choose = lambda east, west: min(best(east, west), key=best(east, west).get)
    assert (choose(1200, 200), choose(600, 600), choose(200, 1200), choose(100, 60)) == (1, 0, -1, 0)


def test_a_silent_crossroad_does_not_stop_its_row(world):
    world.blind[:] = True
    world.blind[[0, 4]] = False                         # only two crossroads of the first row still see
    together, alone = Together(), Alone()
    for lanes in (together, alone):
        lanes(world)
    assert not np.isnan(together.flow[0]).any() and np.isnan(together.flow[1:]).all()
    assert np.isnan(alone.flow[len(rows()[0]):]).all()


def test_nothing_moves_without_a_reason(world):
    for _ in run(world, Fixed(), 200):
        pass
    assert world.flips == 0
