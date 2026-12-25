"""All the pieces together, against each of its parts.

    python -m urbaiq.whole results 60
"""
import sys
from functools import partial
from pathlib import Path

from . import trust
from .eyes import BRAINS, Watchful, Whole
from .usual import MaxPressure, SafeMaxPressure

FIRST = 5_000_000               # hours that nothing else uses


def main(folder, hours):
    trust.main(folder, hours, FIRST, 'whole.json', 'whole', {
        'max_pressure': MaxPressure, 'safety_timer': SafeMaxPressure, 'checked_by_neighbours': Watchful,
        **{f'whole_{k}': partial(Whole, BRAINS / f'alone-{k}.npz') for k in range(5)}})


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
