"""When an intersection goes blind, its neighbours become its eyes.

It does not try to guess every car. That was tried: a wrong guess makes a queue that it cannot see, and that it never
corrects. It keeps a cycle that forgets nobody, and the neighbours tell how to share it: how many cars they sent to me,
and how many came out of my green lights.
"""
import numpy as np

from .usual import MaxPressure
from .world import LEAST_GREEN, STEP

PASS = np.array([.95, .5])      # cars per second through a green light: straight and right on two lanes, left on one
TRAVEL = 3                      # steps of five seconds that a car needs to reach the camera of the next intersection
LOST = 16                       # seconds of each cycle when nobody passes
USUAL, USUAL_LEFT = .09, .2     # cars per second on a road, and share that turns left, when nobody tells


class NeighbourEyes(MaxPressure):
    """Max pressure where the cameras work. Where they do not, a cycle that the neighbours shape."""

    def __init__(self, stay=3, shortest=60, longest=110, room=.75, memory=30, least=(20, 7), most=(65, 20)):
        super().__init__(stay)
        self.shortest, self.longest, self.room, self.fade = shortest, longest, room, 1 / memory
        self.least, self.most = np.array([*least, *least], float), np.array([*most, *most], float)
        self.come = None

    def hears(self, world, i, side):
        j = world.neighbour[i][side]
        return j >= 0 and not world.blind[j]

    def __call__(self, world):
        if self.come is None:
            n = world.count
            self.come = np.full((n, 4), USUAL * STEP)                   # cars that come from each side, every five seconds
            self.left = np.full((n, 4), USUAL * STEP * USUAL_LEFT)      # those that turn left
            self.lights = [np.zeros(n, int)] * (TRAVEL + 1)
            self.ends = np.zeros(n)
        choice = super().__call__(world)
        for i in np.flatnonzero(world.blind):
            self.listen(world, i)
            choice[i] = world.phase[i]
            if world.second >= self.ends[i] and world.since[i] >= LEAST_GREEN:
                choice[i] = (world.phase[i] + 1) % 4
                self.ends[i] = world.second + 3 + self.greens(i)[choice[i]]
        self.lights = [world.phase.copy(), *self.lights[:-1]]
        return choice

    def rescue(self, world, choice):
        return choice                   # the blind ones are treated above

    def listen(self, world, i):
        told, fade, light = [self.hears(world, i, side) for side in range(4)], self.fade, self.lights[TRAVEL][i]
        # Cars that each neighbour saw coming out of my intersection, in the last five seconds
        out = [world.met[world.neighbour[i][side], (side + 2) % 4] if told[side] else 0 for side in range(4)]
        for side in range(4):
            axis, across, next_side = side % 2, (side + 2) % 4, (side + 1) % 4
            if told[side]:
                self.come[i, side] += fade * (world.sent[0, i, side] - self.come[i, side])
            elif told[across]:
                # Nobody tells what comes from here, but it goes straight to a neighbour who does. One car in four turns.
                self.come[i, side] += fade * (1.25 * out[across] * (light == 2 * axis) - self.come[i, side])
            elif any(told):
                self.come[i, side] += fade * (np.mean([self.come[i, k] for k in range(4) if told[k]]) - self.come[i, side])
            turned = out[next_side] * (light == 2 * axis + 1) if told[next_side] else USUAL_LEFT * self.come[i, side]
            self.left[i, side] += fade * (turned - self.left[i, side])

    def greens(self, i):
        """Seconds of green for each phase, in proportion to the busier of its two queues (Webster, 1958)."""
        come = self.come[i] / STEP
        share = np.clip(self.left[i] / np.maximum(self.come[i], .05), .05, .5)
        straight, left = come * (1 - share) / PASS[0], come * share / PASS[1]
        need = .01 + np.array([max(straight[0], straight[2]), max(left[0], left[2]), max(straight[1], straight[3]), max(left[1], left[3])])
        cycle = np.clip((1.5 * LOST + 5) / max(.05, self.room - need.sum()), self.shortest, self.longest)
        return np.clip((cycle - LOST) * need / need.sum(), self.least, self.most)


class CoveredEars(NeighbourEyes):
    """The same cycle, but nobody tells anything. The difference between the two is what the neighbours bring."""

    def hears(self, world, i, side):
        return False
