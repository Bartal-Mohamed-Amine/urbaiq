import libsumo
import numpy as np

from urbaiq.signs import SignWorld, exits
from urbaiq.usual import MaxPressure


def test_messages_between_neighbours_find_the_shortest_way():
    """No random way through the city may be faster than the one of the signs."""
    world = SignWorld(1, city=1, cars_per_hour=500)
    told, turn = world.settle(world.free, np.zeros(world.inside))
    rng = np.random.default_rng(0)
    for road, door in zip(rng.integers(world.inside, size=30), rng.integers(len(exits()), size=30)):
        best = told[road, door]
        for _ in range(300):                            # random walks: none may be faster than the signs
            k, seconds = road, 0.0
            while k < world.inside and seconds < best:
                t = rng.integers(3)
                seconds += world.free[k] + (12, 0, 4)[t]
                k = world.after[k, t]
            if k >= world.inside and world.far_away[k, door] == 0:
                assert seconds >= best - 1e-9


def test_a_full_road_is_avoided():
    world = SignWorld(1, city=1, cars_per_hour=500)
    nothing = np.zeros(world.inside)
    _, before = world.settle(world.free, nothing)
    start, door = next((r, d) for r in world.enters for d in exits() if len(world.path(before, r, d)) > 5)
    way = world.path(before, start, door)
    full = world.free.copy()
    full[world.number[way[2]]] += 1000
    assert way[2] not in world.path(world.settle(full, nothing)[1], start, door)


def test_every_guided_car_still_goes_where_it_wants():
    world = SignWorld(2, city=2, cars_per_hour=2000, follow=1).start()
    lights = MaxPressure()
    while world.second < 600:
        world.step(lights(world))
        for car in libsumo.vehicle.getIDList():
            assert libsumo.vehicle.getRoute(car)[-1].endswith(world.heads[car][0])


def test_nobody_is_guided_without_signs_or_phones():
    world = SignWorld(2, city=2, cars_per_hour=2000).start()
    lights = MaxPressure()
    while world.second < 300:
        world.step(lights(world))
        for car in libsumo.vehicle.getIDList():
            assert list(libsumo.vehicle.getRoute(car)) in list(world.known.values())
