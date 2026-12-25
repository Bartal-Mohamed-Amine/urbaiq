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
```

MIT license.
