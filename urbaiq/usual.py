"""The usual ways to run traffic lights. UrbaIQ must beat them to be worth anything."""
import numpy as np

from .world import SERVES


class Fixed:
    """The same cycle all day, as most cities do. Neighbours start a little later, so that a car can meet green after green."""

    def __init__(self, straight=30, left=10, shift=20):
        self.times = np.cumsum([straight, left, straight, left])
        self.shift = shift

    def __call__(self, world):
        column = np.array([ord(name[0]) - 65 + int(name[1:]) for name in world.names])
        now = (world.second - column * self.shift) % self.times[-1]
        return np.searchsorted(self.times, now, side='right')


BACKUP = Fixed(40, 7)          # the best of six cycles, tried on hours that no test uses


class LongestQueue:
    """Green for the longest queue that the cameras see. Needs nobody else."""

    def __init__(self, stay=3):
        self.stay = stay      # a change costs some seconds of yellow, so the other queue must be clearly longer

    def scores(self, world):
        return np.stack([world.all_seen[:, a] + world.all_seen[:, b] for a, b in SERVES], axis=1)

    def __call__(self, world):
        scores = self.scores(world)
        scores[np.arange(world.count), world.phase] += self.stay
        return self.rescue(world, scores.argmax(1))

    def rescue(self, world, choice):
        """An intersection that sees nothing goes back to a fixed cycle, as real ones do."""
        return np.where(world.blind, BACKUP(world), choice)


class MaxPressure(LongestQueue):
    """Green where many cars wait and the road after the light is free. The reference in research (Varaiya, 2013)."""

    # For cars that come from side s: where they go when they drive straight, and when they turn left
    def scores(self, world):
        ahead = np.zeros((world.count, 4))
        for i in range(world.count):
            for side in range(4):
                j = world.neighbour[i][side]
                if j >= 0:
                    facing = (side + 2) % 4
                    ahead[i, side] = (world.all_seen[j, 2 * facing] + world.all_seen[j, 2 * facing + 1]) / 3
        pressure = np.zeros((world.count, 8))
        for side in range(4):
            pressure[:, 2 * side] = world.all_seen[:, 2 * side] - 2 * ahead[:, (side + 2) % 4]
            pressure[:, 2 * side + 1] = world.all_seen[:, 2 * side + 1] - ahead[:, (side + 1) % 4]
        return np.stack([pressure[:, a] + pressure[:, b] for a, b in SERVES], axis=1)


class SafeMaxPressure(MaxPressure):
    """Max pressure with the safety timer of real controllers: nobody waits longer than two minutes and a half."""

    def rescue(self, world, choice):
        late = np.where(world.waited > 150, world.waited, 0)
        return super().rescue(world, np.where(late.any(1), late.argmax(1), choice))
