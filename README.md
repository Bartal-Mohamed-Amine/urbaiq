# UrbaIQ

Can traffic lights work better if they talk to their neighbours?

Each intersection has its own small brain. It sees only the last 80 metres of its roads, and it can hear short messages from the four intersections around it: *I just sent you six cars. The road after you is full. My light is green towards you.* I call these messages **border signals**. The long-term idea is a puzzle: intersections form districts, districts form a city, and every piece only talks to the pieces it touches.

Before building the puzzle, this first step checks the piece it stands on: **do border signals help at all?**

## The test

The city is a grid of 16 intersections in [SUMO](https://eclipse.dev/sumo/), a traffic simulator used in research. Two brains learn by trial and error (PPO). They have the same size, the same training hours and the same goal. The only difference: one hears its neighbours, the other hears silence.

They are compared with each other, and with three usual methods: a fixed cycle, the longest queue first, and *max pressure*, the reference in research.

### What counts as success, written before the final test

Five trainings of each brain, then 40 hours of traffic that no training has used.

1. **Everything works.** Border signals help if they save at least 2% of the travel time, and the 95% interval stays above zero.
2. **4 cameras out of 16 are broken.** Same rule for the travel time in the whole city. And around the broken intersections, at least 5% fewer cars standing still, with an interval above zero. A blind intersection could still know what its neighbours send it.
3. A brain is worth using only if it also beats max pressure, with an interval above zero.

If a rule is not met, the answer is no, and it will be written here.

## Level 2: neighbours become eyes

A blind intersection does not have to guess in the dark. Its neighbours know how many cars they sent to it, and how many came out of its green lights. With that, it can share its green time between its roads, even if it sees nothing. This part learns nothing: it is a rule that can be read in [`eyes.py`](urbaiq/eyes.py).

It is compared with two others, on 100 hours of traffic that nothing else uses, with 0 to 12 broken cameras out of 16:

- **The usual backup:** a fixed cycle at the broken intersections, the best of the six that I tried.
- **Covered ears:** exactly the same rule, but the neighbours say nothing. Without this twin, I would have counted the gain of a better cycle as a gain of the messages.

**What counts as success, written before the test.** With 4 and with 8 broken cameras: at least 3% less travel time than the usual backup, at least 2% less than covered ears, and every 95% interval above zero.

## Level 3: neighbours catch the liars

A broken camera that says so is the easy case. A **frozen** camera keeps showing the same picture. The light believes it, always gives green to the same road, and the queues reach the next intersections. In my first tries, two frozen cameras out of 16 made the average trip four times longer.

But the neighbours know better: *we sent you ten cars, and you say that nobody came.* A camera that contradicts them is not believed any more, and its intersection becomes a blind one, helped by level 2.

Two faults: 2 cameras that freeze, and 4 cameras that show one road as empty. The rivals are strong on purpose: max pressure with the safety timer of real controllers, and an intersection that **checks itself alone** (a picture that never changes, a road that stays empty for too long), with the best of five settings.

**What counts as success, written before the test,** on 60 hours that nothing else uses: for both faults, at least 3% less travel time than checking alone, with the 95% interval above zero. And without any fault, at most 0.5% slower than plain max pressure.

## What did not work

- **Guessing the hidden queues.** A small neural network learned to guess them from the messages, and its guesses were decent. But when it guessed a queue too small, it stopped serving it, the queue grew, and it never found out. Cars lost 25% more time than with the usual backup.
- **Holding the green for a group of cars that a neighbour announces.** Slightly worse than not holding it.

## What the first small trainings taught

These were one training of each brain, compared on 10 to 14 other hours. They are not results, but they changed the design.

- **With all cameras working, the messages added nothing** (between +0.1% and -1.3%). Each intersection already sees what it needs.
- **With broken cameras, they may help where it matters:** 11% fewer cars standing still around the blind intersections, but almost no change for the whole city (0.8%, which could be luck).
- **Max pressure is hard to beat.** The brains were 0 to 2% faster with all cameras, and slightly slower with broken ones.
- **A blind brain got stuck.** It always chose its favourite light and never changed it, so cars waited 22 minutes. Two things fixed it: keeping a little chance in the choice, and a clock that says how long each side has waited.

## Run it

```bash
pip install -r requirements.txt
python -m pytest
python -m urbaiq.learn border 0      # one training
python -m urbaiq.compare results 40  # every method on the same hours
python -m urbaiq.resist results 100  # more and more broken cameras
python -m urbaiq.trust results 60    # cameras that lie
```

MIT license.
