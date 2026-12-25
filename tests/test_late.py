import numpy as np

from urbaiq.late import ALIKE, LateWorld
from urbaiq.protect import Protect
from urbaiq.signs import SignWorld
from urbaiq.usual import MaxPressure


def drive(world, seconds):
    lights = MaxPressure()
    world.start()
    while world.second < seconds:
        world.step(lights(world))
    return world


def test_without_delay_the_signs_are_those_of_level_8():
    cars = [drive(kind(3, city=3, cars_per_hour=5000, follow=1), 600).count_of for kind in (SignWorld, LateWorld)]
    assert np.array_equal(*cars)


def test_a_late_sign_shows_the_past():
    world = drive(LateWorld(3, city=3, cars_per_hour=5000, follow=1, late=300), 600)
    told = world.diary[-1 - 300 // 5][0]
    straight = world.after[:, 1]
    assert np.array_equal(world.ways[:, 1], told[straight])


def test_saying_less_only_names_good_turns():
    world = drive(LateWorld(4, city=4, cars_per_hour=5000, follow=1, late=300, say='less'), 600)
    road, door = next(iter(world.enters)), next(iter(world.doors))
    k, d = world.number[road], world.doors[door]
    turns = {world.path('sign', road, door)[1] for _ in range(50)}
    for t in range(3):
        if world.all[world.after[k, t]] in turns:
            assert world.ways[k, t, d] < world.ways[k, :, d].min() + ALIKE


def test_the_city_guesses_as_many_cars_as_there_are():
    """The guess is about where they go. How many they are is counted, so it must be exact."""
    world = drive(LateWorld(5, city=5, cars_per_hour=5000, follow=1, late=300, say='crowd'), 900)
    assert abs(world.pool[:world.inside].sum() - sum(k < world.inside for c, k in world.came_from.items())) < 1
    assert world.pool.min() >= 0


def test_no_light_sends_cars_into_a_full_road():
    world = drive(SignWorld(6, city=6, cars_per_hour=5000), 300)
    lights = Protect()
    before = lights.scores(world)
    lights.full = lambda w: np.ones((w.count, 4), bool)
    after = lights.scores(world)
    assert (after <= before).all() and (after < before).any()


def test_a_car_that_jumps_over_a_road_breaks_nothing():
    world = drive(LateWorld(7, city=7, cars_per_hour=5000, follow=1, late=300, say='crowd'), 300)
    car, road = next((c, k) for c, k in world.came_from.items() if k < world.inside)
    far = next(r for r in world.enters if world.number[r] not in world.after[road] and world.number[r] != road)
    before = world.pool[:world.inside].sum()
    world.guess({r: {car} if r == far else set() for r in world.enters})
    assert world.came_from[car] == world.number[far] and abs(world.pool[:world.inside].sum() - before) < 1e-6
