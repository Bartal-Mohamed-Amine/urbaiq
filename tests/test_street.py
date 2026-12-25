import libsumo
import numpy as np

from urbaiq.street import Street, network


def test_one_way_streets_stay_one_way():
    """Rue Ibnou Mounir and its neighbours have one direction only, as in the real Maarif."""
    roads = [e for e in network('maarif').getEdges() if 'Ibnou Mounir' in e.getName()]
    assert roads and not any(e.getID().startswith('-') for e in roads)


def test_every_trip_joins_two_edges_of_the_map():
    street = Street(1)
    ways = [line.split('edges="')[1].split('"')[0].split() for line in street.file.read_text().splitlines() if '<vehicle' in line]
    street.file.unlink()
    assert len(ways) == street.cars > 1000
    for way in ways:
        first, last = (street.edges[street.number[way[k]]] for k in (0, -1))
        assert street.border(first.getFromNode()) and street.border(last.getToNode())
        for a, b in zip(way, way[1:]):
            assert street.number[b] in street.after[street.number[a]]


def test_messages_between_neighbours_give_the_fastest_way():
    street = Street(1)
    street.file.unlink()
    for k in range(0, len(street.edges), 7):
        for door in range(0, len(street.doors), 5):
            way = street.path(street.usual_turn, k, door)
            if way is None:
                assert street.usual[k, door] >= 1e6
                continue
            seconds = sum(street.free[a] + street.lost[a, list(street.after[a]).index(b)] for a, b in zip(way, way[1:]))
            assert np.isclose(seconds, street.usual[k, door])


def test_guided_cars_still_reach_their_door():
    street = Street(2, cars_per_hour=2000, follow=.5, phones=.3).start()
    while street.second < 600:
        street.step()
    for car in libsumo.vehicle.getIDList():
        assert libsumo.vehicle.getRoute(car)[-1] == street.name[street.doors[street.heads[car][0]]]
    street.file.unlink()
