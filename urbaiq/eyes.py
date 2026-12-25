"""When an intersection goes blind, its neighbours become its eyes.

It does not try to guess every car. That was tried: a wrong guess makes a queue that it cannot see, and that it never
corrects. It keeps a cycle that forgets nobody, and the neighbours tell how to share it: how many cars they sent to me,
and how many came out of my green lights.
"""
from pathlib import Path

import numpy as np

from .mind import Trained
from .usual import MaxPressure
from .world import LEAST_GREEN, STEP

BRAINS = Path(__file__).parent.parent / 'brains'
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
        choice = self.usual(world)
        for i in np.flatnonzero(world.blind):
            self.listen(world, i)
            choice[i] = world.phase[i]
            if world.second >= self.ends[i] and world.since[i] >= LEAST_GREEN:
                choice[i] = (world.phase[i] + 1) % 4
                self.ends[i] = world.second + 3 + self.greens(i)[choice[i]]
        self.lights = [world.phase.copy(), *self.lights[:-1]]
        return choice

    def usual(self, world):
        """What to do where the camera works."""
        return MaxPressure.__call__(self, world)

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


class Checked(NeighbourEyes):
    """A camera that is not believed any more is treated as broken. The two classes below differ only in how they judge."""

    def __call__(self, world):
        if self.come is None:
            self.known = world.blind.copy()                 # these say themselves that they are broken
        world.blind = self.known | self.judge(world)
        return super().__call__(world)


class Watchful(Checked):
    """The neighbours check every camera: "we sent you ten cars, and you say that nobody came"."""

    def __init__(self, window=18, enough=5, share=.25, **options):
        super().__init__(**options)
        self.window, self.enough, self.share = window, enough, share
        self.said, self.saw, self.doubt = [], [], None

    def judge(self, world):
        told = np.array([[self.hears(world, i, side) for side in range(4)] for i in range(world.count)])
        self.said = [*self.said, world.sent[TRAVEL] * told][-self.window:]          # sent 15 seconds ago, so they should be here
        self.saw = [*self.saw, world.met * told][-self.window:]
        said, saw = np.sum(self.said, 0), np.sum(self.saw, 0)
        if self.doubt is None:
            self.doubt = np.zeros_like(told)
        # A doubt needs a clear contradiction, and ends only with a clear agreement
        self.doubt = np.where(self.doubt, ~((said >= self.enough) & (saw > .5 * said)), (said >= self.enough) & (saw <= self.share * said))
        return self.doubt.any(1)


class CheckedAlone(Checked):
    """No neighbour. An intersection doubts its own camera when the picture never changes, or when a road stays empty for long."""

    def __init__(self, same=60, empty=400, **options):
        super().__init__(**options)
        self.same, self.empty = same, empty
        self.last = None

    def hears(self, world, i, side):
        return False

    def judge(self, world):
        if self.last is None:
            self.last, self.still, self.nobody = world.all_seen.copy(), np.zeros(world.count), np.zeros((world.count, 4))
        same = (world.all_seen == self.last).all(1) & (world.all_seen.sum(1) > 0)
        self.still = np.where(same, self.still + STEP, 0)
        self.nobody = np.where(world.all_seen.reshape(-1, 4, 2).sum(2) == 0, self.nobody + STEP, 0)
        self.last = world.all_seen.copy()
        return (self.still >= self.same) | (self.nobody >= self.empty).any(1)


class CoveredEars(NeighbourEyes):
    """The same cycle, but nobody tells anything. The difference between the two is what the neighbours bring."""

    def hears(self, world, i, side):
        return False


class Whole(Watchful):
    """The best pieces together: a brain that learned alone where the camera is trusted, and the neighbours everywhere else."""

    def __init__(self, brain=BRAINS / 'alone-0.npz', **options):
        super().__init__(**options)
        self.brain = Trained(brain)

    def usual(self, world):
        return self.brain(world)
