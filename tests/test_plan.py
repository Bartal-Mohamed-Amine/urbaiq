import numpy as np

from urbaiq.lanes import MINE, YOURS
from urbaiq.plan import MOST, PlanWorld
from urbaiq.usual import MaxPressure


def test_lanes_follow_the_cars_and_never_open_twice():
    world, lights = PlanWorld(5, city=5, cars_per_hour=9000, phones=.3, follow=.35, lanes=True, around=True).start(), MaxPressure()
    while world.second < 1200:
        world.step(lights(world))
        for a, b in world.pairs:
            for one, other in ((a, b), (b, a)):
                assert world.nobody(one, YOURS) or world.nobody(other, MINE)
    assert world.flips > 0


def test_a_road_with_three_lanes_looks_less_crowded():
    world = PlanWorld(5, city=5, cars_per_hour=500, lanes=True).start()
    world.count_of[:] = 12
    pair = next(p for p in world.pairs if all(world.number[r] < world.inside for r in p))
    world.pairs[pair] = 1
    crowd = world.crowd()
    assert [round(crowd[world.number[r]]) for r in pair] == [8, 24]


def test_left_turns_cost_more_only_where_it_is_full():
    world = PlanWorld(5, city=5, cars_per_hour=500, around=True).start()
    world.jam[:] = 0
    world.jam[3] = 1000
    price = world.detour()
    assert set(price) == {0, MOST}
    assert all((p == MOST) == (i == 3) for p, (i, _) in zip(price, world.enters.values()))


def test_without_its_parts_it_is_the_city_of_level_8():
    from urbaiq.signs import SignWorld
    counts = []
    for kind in (SignWorld, PlanWorld):
        world, lights = kind(6, city=6, cars_per_hour=5000, follow=.5).start(), MaxPressure()
        while world.second < 600:
            world.step(lights(world))
        counts.append(world.count_of.copy())
    assert np.array_equal(*counts)
