"""Learn by trial and error, with PPO (Schulman et al., 2017).

    python -m urbaiq.learn border 0        # what it hears, and the number of the try
"""
import argparse
import json
import multiprocessing as mp
import time
from pathlib import Path

import numpy as np

from .mind import INPUTS, SIZE, choose, see, teacher_view, think
from .world import SERVES, World

FORGET, SMOOTH = .97, .95       # how far ahead it looks (about three minutes), and how smooth the estimates are
TRAINING = 1_000_000            # training hours have numbers from here on, so they never meet the test hours


def reward(world):
    """Fewer cars standing still, here first, and also next door: pushing a queue to the neighbour is not a success."""
    mine = world.road_stopped()
    near = np.array([sum(mine[j] for j in around if j >= 0) for around in world.neighbour])
    return -(mine + .25 * near) / 40


def practise(task):
    """One hour in the simulated city. Runs in its own process."""
    weights, hears, seed = task
    rng = np.random.default_rng(seed)
    broken = int(rng.integers(1, 7)) if rng.random() < .5 else 0      # half of the hours, some cameras are broken
    world = World(seed, broken).start()
    views, judged, acts, logs, free, rewards = [], [], [], [], [], []
    done = False
    while not done:
        view = see(world, hears)
        act, chance = choose(think(weights, view), rng)
        may = world.may_change()
        act = np.where(may, act, world.phase)
        views.append(view)
        judged.append(teacher_view(world))
        acts.append(act)
        logs.append(np.log(chance[np.arange(world.count), act] + 1e-9))
        free.append(may)
        done = world.step(act)
        rewards.append(reward(world))
    judged.append(teacher_view(world))
    return [np.array(x, np.float32) for x in (views, judged, logs, rewards)] + [np.array(acts), np.array(free), world.result()]


def main():
    import torch
    from torch import nn

    ask = argparse.ArgumentParser()
    ask.add_argument('hears', choices=['alone', 'border'])
    ask.add_argument('attempt', type=int)
    ask.add_argument('--hours', type=int, default=480)
    ask.add_argument('--workers', type=int, default=mp.cpu_count())
    ask.add_argument('--out', default='results')
    a = ask.parse_args()
    torch.manual_seed(a.attempt)
    torch.set_num_threads(a.workers)
    rng = np.random.default_rng(a.attempt)

    def network(inputs, outputs, last):
        net = nn.Sequential(nn.Linear(inputs, SIZE), nn.Tanh(), nn.Linear(SIZE, SIZE), nn.Tanh(), nn.Linear(SIZE, outputs))
        for layer, gain in zip(net[::2], (2 ** .5, 2 ** .5, last)):
            nn.init.orthogonal_(layer.weight, gain)
            nn.init.zeros_(layer.bias)
        return net

    actor, judge = network(INPUTS, len(SERVES), .01), network(INPUTS, 1, 1)
    optimiser = torch.optim.Adam([*actor.parameters(), *judge.parameters()], lr=5e-4)
    rounds, out, log, begin = a.hours // a.workers, Path(a.out), [], time.time()
    out.mkdir(parents=True, exist_ok=True)
    with mp.get_context('spawn').Pool(a.workers) as pool:
        for turn in range(rounds):
            left = 1 - turn / rounds
            optimiser.param_groups[0]['lr'] = 5e-4 * max(left, .1)
            weights = {k: v.detach().numpy() for k, v in actor.state_dict().items()}
            # The two brains of the same number practise in the same hours
            seeds = [TRAINING + a.attempt * 100_000 + turn * a.workers + k for k in range(a.workers)]
            batches, times = [], []
            for views, judged, logs, rewards, acts, free, seconds in pool.map(practise, [(weights, a.hears, s) for s in seeds]):
                with torch.no_grad():
                    value = judge(torch.from_numpy(judged))[..., 0].numpy()
                gain, later = np.zeros_like(rewards), 0
                for t in reversed(range(len(rewards))):  # the hour ends but the traffic goes on, so the last value counts
                    later = rewards[t] + FORGET * value[t + 1] - value[t] + FORGET * SMOOTH * later
                    gain[t] = later
                batches.append([x.reshape(-1, *x.shape[2:]) for x in (views, judged[:-1], logs, acts, free, gain, gain + value[:-1])])
                times.append(seconds)
            views, judged, logs, acts, free, gain, target = (torch.from_numpy(np.concatenate(x)) for x in zip(*batches))
            gain = (gain - gain[free].mean()) / (gain[free].std() + 1e-6)
            for _ in range(5):
                for part in torch.from_numpy(rng.permutation(len(views))).split(2048):
                    choice = torch.distributions.Categorical(logits=actor(views[part]))
                    ratio = (choice.log_prob(acts[part]) - logs[part]).exp()
                    use = free[part].float()        # during yellow and minimum green there is nothing to decide
                    better = torch.min(ratio * gain[part], ratio.clamp(.8, 1.2) * gain[part])
                    loss = -((better + .01 * max(left, .1) * choice.entropy()) * use).sum() / use.sum() + .5 * (judge(judged[part])[:, 0] - target[part]).pow(2).mean()
                    optimiser.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_([*actor.parameters(), *judge.parameters()], .5)
                    optimiser.step()
            log.append({'hours': (turn + 1) * a.workers, 'seconds_per_car': float(np.mean(times))})
            if turn % 10 == 0 or turn == rounds - 1:
                recent = np.mean([x['seconds_per_car'] for x in log[-10:]])
                print(f'{log[-1]["hours"]:5d} hours  {recent:6.0f} s per car  ({time.time() - begin:.0f} s)', flush=True)
                np.savez(out / f'{a.hears}-{a.attempt}.npz', hears=a.hears, **{k: v.detach().numpy() for k, v in actor.state_dict().items()})
    (out / f'{a.hears}-{a.attempt}.json').write_text(json.dumps(log))


if __name__ == '__main__':
    main()
