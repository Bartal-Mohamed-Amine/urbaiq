"""The brain of an intersection: a small neural network, the same for all sixteen."""
import numpy as np

from .world import BORDER, LOCAL

SIZE = 64
# What a brain can hear. The deaf one has the same size, but the messages of its neighbours are replaced by zeros.
HEARS = ('alone', 'border')


def see(world, hears):
    border = world.border()
    return np.concatenate([world.local(), border if hears == 'border' else np.zeros_like(border)], axis=1).astype(np.float32)


def teacher_view(world):
    """While learning, a judge that sees everything says how good a situation is. It is the same for both brains, and is not used afterwards."""
    return np.concatenate([world.local(), world.border()], axis=1).astype(np.float32)


def think(weights, view):
    """The same computation as the network in learn.py, in numpy: the simulation does not need PyTorch."""
    x = view
    for k in range(2):
        x = np.tanh(x @ weights[f'{2 * k}.weight'].T + weights[f'{2 * k}.bias'])
    return x @ weights['4.weight'].T + weights['4.bias']


def choose(score, rng):
    """Pick a light with the chances that the network gives, and also return the chances."""
    chance = np.exp(score - score.max(1, keepdims=True))
    chance /= chance.sum(1, keepdims=True)
    return np.minimum((chance.cumsum(1) <= rng.random((len(score), 1))).sum(1), score.shape[1] - 1), chance


class Trained:
    """A trained brain used as a traffic light method. It keeps the small part of chance that it learned with:
    a blind intersection that always takes its favourite light would never change it."""

    def __init__(self, file):
        self.rng = np.random.default_rng(0)
        with np.load(file) as saved:
            self.hears = str(saved['hears'])
            self.weights = {k: saved[k] for k in saved.files if k != 'hears'}

    def __call__(self, world):
        return choose(think(self.weights, see(world, self.hears)), self.rng)[0]


INPUTS = LOCAL + BORDER
