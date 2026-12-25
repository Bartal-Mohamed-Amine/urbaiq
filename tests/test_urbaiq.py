import numpy as np
import pytest

from urbaiq.city import gates, paths
from urbaiq.compare import interval
from urbaiq.district import SHARES, echo, equations, solvable
from urbaiq.eyes import BRAINS, CheckedAlone, CoveredEars, NeighbourEyes, Watchful, Whole
from urbaiq.lost import Lossy
from urbaiq.mind import INPUTS, SIZE, Trained, choose, see, think
from urbaiq.traffic import write
from urbaiq.usual import Fixed, MaxPressure
from urbaiq.world import LEAST_GREEN, PHASES, World


@pytest.fixture
def world():
    return World(3, cars_per_hour=4000).start()


def drive(world, act, steps):
    for _ in range(steps):
        world.step(act(world))


def test_the_same_number_gives_the_same_hour():
    results = []
    for _ in range(2):
        world = World(5, cars_per_hour=3000).start()
        drive(world, MaxPressure(), 100)
        results.append(world.lost)
    assert results[0] == results[1]
    assert write(5)[1] != write(6)[1]


def test_no_two_crossing_ways_are_green_together():
    north_south, east_west = [*range(4), *range(8, 12)], [*range(4, 8), *range(12, 16)]
    for phase in PHASES:
        assert not (any(phase[i] == 'G' for i in north_south) and any(phase[i] == 'G' for i in east_west))


def test_neighbours_know_each_other(world):
    for i, around in enumerate(world.neighbour):
        for side, j in enumerate(around):
            if j >= 0:
                assert world.neighbour[j][(side + 2) % 4] == i
    assert sum(j >= 0 for around in world.neighbour for j in around) == 48


def test_a_light_stays_green_long_enough(world):
    rng, length = np.random.default_rng(0), np.full(world.count, LEAST_GREEN)
    for _ in range(60):
        before = world.phase.copy()
        world.step(rng.integers(0, 4, world.count))
        changed = world.phase != before
        assert (length[changed] >= LEAST_GREEN - 5).all()
        length = np.where(changed, 0, length + 5)


def test_a_neighbour_tells_only_the_truth(world):
    """Cars that leave one intersection are announced to the next, and reach its camera a little later."""
    drive(world, Fixed(), 60)
    told = world.border().reshape(world.count, 4, 5)
    for i, around in enumerate(world.neighbour):
        for side, j in enumerate(around):
            if j < 0:
                assert (told[i, side] == 0).all()
            else:
                facing = (side + 2) % 4
                assert told[i, side, 2] == pytest.approx(world.stopped[j, 2 * facing: 2 * facing + 2].sum() / 10)
                assert told[i, side, 4] == 1
    assert told[..., 0].sum() > 0


def test_a_broken_intersection_sees_nothing_and_says_nothing():
    world = World(3, broken=4, cars_per_hour=4000).start()
    drive(world, Fixed(), 60)
    assert world.blind.sum() == 4
    assert (world.local()[world.blind][:, :16] == 0).all()
    told = world.border().reshape(world.count, 4, 5)
    for i, around in enumerate(world.neighbour):
        for side, j in enumerate(around):
            if j >= 0:
                assert (told[i, side] == 0).all() == world.blind[j]


def test_the_deaf_brain_hears_nothing(world):
    drive(world, Fixed(), 40)
    alone, border = see(world, 'alone'), see(world, 'border')
    assert alone.shape == border.shape == (16, INPUTS)
    assert (alone[:, -20:] == 0).all() and (border[:, -20:] != 0).any()
    assert (alone[:, :-20] == border[:, :-20]).all()


def test_numpy_thinks_like_pytorch():
    torch = pytest.importorskip('torch')
    nn = torch.nn
    net = nn.Sequential(nn.Linear(INPUTS, SIZE), nn.Tanh(), nn.Linear(SIZE, SIZE), nn.Tanh(), nn.Linear(SIZE, 4))
    view = np.random.default_rng(0).random((16, INPUTS), np.float32)
    weights = {k: v.detach().numpy() for k, v in net.state_dict().items()}
    assert think(weights, view) == pytest.approx(net(torch.from_numpy(view)).detach().numpy(), abs=1e-5)


def test_choices_follow_the_chances():
    rng, score = np.random.default_rng(0), np.log(np.tile([[.1, .2, .3, .4]], (50_000, 1)))
    picked, _ = choose(score, rng)
    assert np.bincount(picked, minlength=4) / len(picked) == pytest.approx([.1, .2, .3, .4], abs=.01)


def test_the_interval_counts_the_tries_too():
    """Ten hours of one lucky try must not look as sure as ten hours of many tries."""
    rng = np.random.default_rng(1)
    tries = rng.normal(0, 5, (5, 1)) + rng.normal(0, 1, (5, 40))
    low, high = interval(tries)
    assert high - low > 3


def test_every_gate_can_reach_every_other_side():
    for start in ('west', 'south'):
        for end in ('east', 'north'):
            assert paths(gates()[start, 'in'][0], gates()[end, 'out'][3])


def test_with_working_cameras_the_neighbours_change_nothing():
    lost = []
    for method in (MaxPressure, NeighbourEyes):
        world = World(3, cars_per_hour=4000).start()
        drive(world, method(), 60)
        lost.append(world.lost)
    assert lost[0] == lost[1]


def test_a_blind_intersection_never_uses_its_own_camera():
    """Changing what it would have seen must not change what it does."""
    lost = []
    for lie in (0, 50):
        world, act = World(8, broken=4, cars_per_hour=5000).start(), NeighbourEyes()
        for _ in range(150):
            world.seen[world.blind] += lie
            world.stopped[world.blind] += lie
            world.step(act(world))
        lost.append(world.lost)
    assert lost[0] == lost[1]


def test_a_blind_intersection_forgets_nobody():
    for method in (NeighbourEyes, CoveredEars):
        world, act, longest = World(8, broken=8, cars_per_hour=5000).start(), method(), 0
        for _ in range(200):
            world.step(act(world))
            longest = max(longest, world.waited[world.blind].max())
        assert longest <= 150


def test_the_busy_road_gets_more_green():
    act = NeighbourEyes()
    act.come, act.left = np.array([[.2, 1.5, .2, 1.5]]), np.array([[.04, .3, .04, .3]])
    greens = act.greens(0)
    assert greens[2] > 1.5 * greens[0]


def test_neighbours_catch_a_frozen_camera_and_accuse_nobody_else():
    world, act = World(4, cars_per_hour=5000, frozen=2).start(), Watchful()
    for _ in range(300):
        world.step(act(world))
        if world.second <= world.fault_at:
            assert not world.blind.any()
    assert (world.blind == world.freezes).all()


def test_a_frozen_camera_really_shows_an_old_picture():
    world = World(4, cars_per_hour=5000, frozen=2).start()
    drive(world, Fixed(), 130)
    picture = world.all_seen[world.freezes].copy()
    drive(world, Fixed(), 30)
    assert (world.all_seen[world.freezes] == picture).all()
    assert (world.seen[world.freezes] != picture).any()


def test_the_rival_without_neighbours_hears_nothing():
    world = World(4, cars_per_hour=5000, frozen=2).start()
    assert not any(CheckedAlone().hears(world, i, side) for i in range(world.count) for side in range(4))


def test_the_whole_system_uses_its_brain_where_it_can_see():
    world, whole = World(6, broken=4, cars_per_hour=5000).start(), Whole()
    drive(world, Fixed(), 40)
    brain = Trained(BRAINS / 'alone-0.npz')
    sees = ~world.blind
    assert (whole(world)[sees] == brain(world)[sees]).all()


def flows_of_a_made_up_city(world, rng):
    """Flows that respect the equations everywhere: random cars at the gates, then every road follows."""
    everything = np.ones(world.count, bool)
    place, lines, _, habit = equations(world, everything)
    values = np.where(habit, rng.uniform(.2, 1, len(place)), 0)
    return np.linalg.solve(lines, values).reshape(world.count, 4)


def test_a_silent_district_is_found_again_from_its_borders(world):
    flow = flows_of_a_made_up_city(world, np.random.default_rng(0))
    went = np.array([[sum(share * flow[i, (side - turn) % 4] for turn, share in SHARES.items()) for side in range(4)] for i in range(world.count)])
    blind = np.zeros(world.count, bool)
    blind[[5, 6, 9, 10]] = True                     # the four intersections in the middle
    place, lines, values, habit = equations(world, blind, flow, went)
    found = np.linalg.lstsq(lines[~habit], values[~habit], rcond=None)[0]
    assert found == pytest.approx([flow[road] for road in place], abs=1e-6)


def test_what_can_be_solved(world):
    blind = np.zeros(world.count, bool)
    blind[[0, 1, 4, 5]] = True                      # a district in a corner of the city
    assert solvable(world, blind) and echo(world, blind) > 1
    assert not solvable(world, np.ones(world.count, bool)), "when everybody is silent, nobody can know"


def test_a_running_total_repairs_the_messages_lost_before_it():
    news = np.random.default_rng(1).integers(0, 4, (400, 2, 16, 4)).astype(float)
    counts, totals = Lossy(.6, False), Lossy(.6, True)
    heard = [sum(ears.receive(n) for n in news).sum() for ears in (counts, totals)]
    assert heard[0] < .45 * news.sum()
    assert heard[1] + totals.owed.sum() == news.sum() and heard[1] > .98 * news.sum()
