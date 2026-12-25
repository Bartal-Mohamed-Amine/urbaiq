# UrbaIQ

**What happens to a city when its traffic cameras fail? Here, the neighbours step in.**

Each intersection runs its own lights and sees only the last 80 metres of its roads. It also talks to the four intersections around it: *I just sent you six cars. The road after you is full.* I call these messages **border signals**.

**[Watch two cities with the same two frozen cameras](https://bartal-mohamed-amine.github.io/urbaiq/)**

[![The same city twice: a long queue on the left, where nobody checks the cameras](docs/page.png)](https://bartal-mohamed-amine.github.io/urbaiq/)

It can also **guide the drivers**: signs at the crossroads that share the traffic between the streets. Below, the same busy hour in Maârif, a real neighbourhood of Casablanca, with invented traffic. [Averages and limits](#level-11-real-streets-in-maârif)

[![The same hour in Maârif: first full streets, then the traffic is shared](docs/maarif.svg)](#level-11-real-streets-in-maârif)

## In short

Until level 10, the city is a grid of 16 intersections in [SUMO](https://eclipse.dev/sumo/), a traffic simulator used in research. I started with one idea: lights that talk should work better. **It was wrong, and then it was right somewhere else.**

| Question | Answer |
|---|---|
| When every camera works, do border signals help? | **No.** 0.5% slower, which is nothing |
| When a camera is broken, can the neighbours replace it? | **Yes.** Up to 9% less travel time than the usual backup |
| When a camera lies, can the neighbours catch it? | **Yes.** In about a minute, and the city stays almost normal |
| When a whole district goes silent, can equations find its traffic? | **A little.** 1.5% better than only asking the neighbours |
| Can the empty side of a road lend a lane to the full side? | **Yes.** 23% less travel time, and 44% less than roads that decide alone when cameras break |
| Does it work in real streets? | **Yes, in Maârif, for the signs.** 11% faster than with phones only, and 13% faster than if everybody had a phone |
| Can signs share the traffic, without phones? | **Yes.** 14% less travel time when 30% of drivers already have a phone, 39% less than when everybody takes the closest way |
| Can signs and moving lanes help each other? | **Yes, in a busy city.** 23% fewer seconds than with phones only. When the city is full, the lanes should stay still |
| Are late signs dangerous? | **Yes, when everybody obeys them:** 48% slower. Naming several good turns, or imagining the crowd, wins back more than half of it |
| When 60% of the messages are lost, does it still work? | **Yes.** No difference, if each message carries a running total |

Seconds that a car needs to cross the city, on average over 60 hours of traffic:

| | All cameras work | 2 of 16 frozen | 4 roads wrongly shown empty |
|---|---|---|---|
| Max pressure, the reference in research | 217 | 879 | 321 |
| The same, with the safety timer of real controllers | 220 | 376 | 282 |
| **UrbaIQ** | **210** | **226** | **235** |

For every test, I wrote what would count as success **before** running it, and used hours of traffic that nothing else had used.

## Level 1: do border signals help? No.

Two brains learned by trial and error (PPO), five times each, during 1,000 hours of traffic. Same size, same goal, same hours. One hears its neighbours, the other hears silence. Then 40 new hours.

| Rule written before | Result | |
|---|---|---|
| All cameras work: at least 2% faster with the signals | 0.5% slower (between -1.0 and +0.1) | Failed |
| 4 of 16 broken: at least 2% faster | 1.2% faster (between -1.6 and +4.1) | Failed |
| 4 of 16 broken: 5% fewer cars stopped there | 0.6% more (between 8.1 more and 6.2 fewer) | Failed |

An intersection that sees its own queues does not need to be told about them. An early trial with one training had shown 11% fewer stopped cars around the broken cameras. With five trainings it disappeared: it was luck.

One thing did work: **the brain that learned alone beats max pressure by 3.6%** when all cameras work (between 2.6 and 4.7).

## Level 2: the neighbours become the eyes

So the signals are useless when you can see. What about when you cannot?

The neighbours know how many cars they sent to a blind intersection, and how many came out of its green lights. That is enough to share its green time fairly between its roads. No learning here, only a rule of about sixty lines in [`eyes.py`](urbaiq/eyes.py).

I compared it with the usual backup, a well-tuned fixed cycle, and with a twin that has **covered ears**: the same rule, but nobody tells it anything. Without the twin, I would have credited the messages with the gain of a better cycle.

| Broken cameras, of 16 | Less travel time than the usual backup | Of which, thanks to the messages |
|---|---|---|
| 2 | 6.7% | 4.9% |
| 4 | 9.1% | 5.9% |
| 6 | 8.7% | 5.1% |
| 8 | 8.3% | 4.2% |
| 12 | 6.2% | 1.2% |

The rules asked for 3% and 2% with 4 and with 8 broken cameras, and every interval above zero, on 100 hours. **Passed.** With 12 broken cameras, almost nobody is left to speak, and the messages stop helping.

## Level 3: the neighbours catch the liars

A broken camera that says so is the easy case. A **frozen** one keeps showing the same picture. Its light believes it and always helps the same road, until the queues block the next intersections: two frozen cameras make the average trip four times longer.

But the neighbours know better: *we sent you ten cars, and you say that nobody came.* A camera that contradicts them is not believed any more, and level 2 takes over.

The strongest rival has no neighbours but doubts itself: a picture that never changes, a road that stays empty for too long. I gave it the best of five settings.

| Rule written before, on 60 hours | Result | |
|---|---|---|
| 2 frozen cameras: 3% faster than checking alone | 5.0% (between 3.2 and 6.9) | Passed |
| 4 roads shown empty: 3% faster than checking alone | 7.0% (between 3.8 and 10.0) | Passed |
| No fault: at most 0.5% slower than max pressure | no difference | Passed |

A road shown as empty is found in 109 seconds instead of 386. But only 70% of them are found: at the edge of the city, some roads have no neighbour to ask.

## Level 4: all the pieces together

The brain that learned alone drives where the camera is trusted. The neighbours check it, and replace its eyes when needed.

**What counts as success, written before the test,** on 60 new hours and with all five brains: without fault, at least 2% faster than max pressure. With each fault, at least 2% faster than level 3. Every 95% interval above zero.

| Rule written before | Result | |
|---|---|---|
| No fault: 2% faster than max pressure | 3.7% (between 2.7 and 4.7) | Passed |
| 2 frozen cameras: 2% faster than level 3 | 4.4% (between 3.2 and 5.8) | Passed |
| 4 roads shown empty: 2% faster than level 3 | 5.8% (between 4.5 and 7.0) | Passed |

Seconds that a car needs to cross the city, on these 60 hours:

| | All cameras work | 2 of 16 frozen | 4 roads wrongly shown empty |
|---|---|---|---|
| Max pressure | 217 | 879 | 321 |
| With a safety timer | 220 | 376 | 282 |
| Level 3 | 217 | 236 | 249 |
| **The whole system** | **210** | **226** | **235** |

With two frozen cameras, the whole system is only 4% slower than max pressure in a city where nothing is broken.

## Level 5: a whole district goes silent

A power cut does not choose its cameras one by one. When four neighbouring intersections go silent together, some roads have nobody left on either end to count their cars.

But cars do not vanish. What leaves an intersection came in by its other roads: about 60% straight, 20% from each turn. So each hidden road gives an equation, and what the borders count gives the others. [`district.py`](urbaiq/district.py) solves them together, and every hidden road gets its flow back.

On paper, it works for every silent square I tried, except the whole city. But a counting error at the border grows on its way inside. This is by how much, at worst, in a city of 36 intersections:

| Silent square | In the middle of the city | On an edge | In a corner |
|---|---|---|---|
| 2 x 2 | 1.2 times | 3.7 times | 7.5 times |
| 3 x 3 | 1.4 times | 7.2 times | 26 times |
| 4 x 4 | 1.5 times | 13 times | 111 times |

What matters is not how big the silent district is, but **how much of it is surrounded by neighbours who can speak**.

| Rule written before, on 200 hours | Result | |
|---|---|---|
| A silent square of 4: at least 2% faster than level 2 | 1.5% (between 0.9 and 2.2) | Failed |
| 8 broken at random: at least 2% faster than level 2 | 0.6% slower (between -1.3 and +0.2) | Failed |

The equations bring a small, real gain when a district goes dark, and nothing when the broken cameras are scattered: there, almost every road already has a neighbour to speak for it. My first trials, on 16 hours, had promised 3 to 4% in both cases. The simple rule of level 2 is hard to beat.

## Level 6: messages that never arrive

So far every message arrived. Real networks lose some.

A message that says *three cars since my last message* is gone for ever when it is lost. A message that says *1,482 cars since this morning* repairs all the lost ones before it. So the neighbours can send [running totals](urbaiq/lost.py) instead.

| Rule written before, on 100 hours with 8 broken cameras and 60% of the messages lost | Result | |
|---|---|---|
| Running totals: at most 2% slower than a perfect network | no difference (between 0.4% slower and 0.5% faster) | Passed |
| Running totals: at least 2% faster than simple counts | 1.7% (between 0.8 and 2.7) | Failed |

Running totals make the loss disappear. But the damage was smaller than I expected: with simple counts and 60% of the messages lost, the city is only 1.9% slower. The green time depends on *how the traffic is shared* between the roads, and losing messages everywhere hardly changes the shares. Running totals still cost nothing, so they stay.

## Level 7: roads that breathe

In the morning, one side of the road is full and the other is empty. In the evening, it is the opposite. So the empty side lends its middle lane: 2 + 2 lanes become 3 + 1.

Cities that do this change the lane at the same time every day. Here the intersections decide. Those of the same row share what they count, compare the time lost with each choice, and turn their lanes together. A lane opens to one side only when the last car of the other side has left it, and [a test](tests/test_lanes.py) checks this at every step.

Each day has a morning rush and an evening rush, squeezed into two hours. Four ways to use the lanes: **fixed** (2 + 2 all day), a **clock**, each road **alone** with its own cameras, and the roads of a row **together**.

![The same road with fixed lanes, in the morning and in the evening](docs/lanes.svg)

Seconds that a car needs to cross the city, on 60 new days of each kind:

| Kind of day | Fixed | Clock | Each road alone | **Together** |
|---|---|---|---|---|
| Usual | 313 | 237 | 242 | **237** |
| The rush comes late | 294 | 254 | 236 | **232** |
| The rush goes the other way | 314 | 331 | 241 | **237** |
| Holiday, no rush | 200 | 196 | 200 | **200** |
| Usual, with 6 of 16 cameras broken | 635 | 302 | 619 | **323** |

| Rule written before the test | Result | |
|---|---|---|
| Usual: at least 10% faster than fixed lanes | 22.9% (between 21.1 and 24.7) | Passed |
| Usual: at most 3% slower than the clock | the same (between 0.4% slower and 0.6% faster) | Passed |
| Late rush: at least 2% faster than the clock | 8.0% (between 6.2 and 9.9) | Passed |
| Rush the other way: at least 10% faster than the clock | 26.8% (between 24.6 and 29.0) | Passed |
| Holiday: at most 1% slower than fixed lanes | the same | Passed |
| 6 broken cameras: at least 15% faster than each road alone | 44.0% (between 40.6 and 47.2) | Passed |

When every camera works, a road can decide almost as well alone: talking brings less than 2%. **When cameras break, talking is what saves the city.** A road next to a blind crossroad cannot compare its two sides, so it never lends its lane, and one stuck road is enough to block its row. Together, the crossroads that still see decide for the blind ones.

The clock keeps one win: on a usual day with broken cameras, it is 7% faster, because it needs no camera at all. A real city should keep it as a last resort.

## Level 8: signs that share the traffic

The closest road is not always the fastest: everybody knows it, so everybody takes it. A phone can show another way, but many drivers do not use one, and a phone looks for the best way *for its driver*, not for the city.

So the city itself speaks. Each crossroad has a sign: *to this exit, turn left*. The signs change every five seconds, and a road that fills up looks longer to them than it is, because one more car slows down all those behind it.

No central computer: each crossroad only hears from its neighbours how far each exit is, adds its own road, and keeps the best turn. This is how the first networks of the internet found their ways (Bellman-Ford).

Every hour of this test is a new city, with blocks of different lengths. The strong rival is a city where **every** driver has a phone with perfect, live information.

![The same hour twice: one road full and the others empty, then the traffic shared](docs/share.svg)

Seconds that a car needs to cross the city, on 100 new cities:

| Who guides the drivers | Busy | Quiet |
|---|---|---|
| Nobody: everybody takes the closest way | 455 | 192 |
| 30% have a phone | 311 | 191 |
| **30% have a phone, half of the others follow the signs** | **259** | **190** |
| Everybody has a perfect phone | 255 | 191 |
| **Everybody follows the signs** | **250** | **190** |

| Rule written before the test | Result | |
|---|---|---|
| Busy, 30% phones: at least 10% faster with the signs | 14.0% (between 11.9 and 16.3) | Passed |
| Busy, signs for all against phones for all: at least 1% faster | 1.9% (between 1.5 and 2.2) | Passed |
| Quiet, 30% phones: at most 1% slower with the signs | 0.3% faster (between 0.1 and 0.5) | Passed |

Most of the gain comes from **reaching drivers who have no phone**. Only a small part, 1.9%, comes from thinking of the whole city instead of each driver. And it is enough that half of the drivers without a phone obey: the city is then only 1.3% slower than with a perfect phone in every car.

## Level 9: the city follows its own plan

Level 7 moves the lanes, level 8 moves the drivers. They can help each other: the signs send cars to a road, and the road opens a lane for them. The signs then see that this road has three lanes, and can send more.

A third part comes from research on [left turns](https://pure.psu.edu/en/publications/improving-urban-street-network-efficiency-by-prohibiting-conflict/): a car that turns left stops everybody else, so a full crossroad works better when its drivers go around the block. Here, each crossroad raises the price of its left turns only while it is full.

Seconds that a car needs to cross the city, on 100 new cities of each kind. 30% of the drivers have a phone, and where there are signs, half of the others follow them:

| | Quiet | Busy | Full: more cars than the city can take |
|---|---|---|---|
| Phones only | 190 | 305 | 619 |
| Lanes that move | 187 | 287 | 669 |
| Signs | 190 | 255 | **477** |
| **Signs and lanes** | 188 | **233** | 484 |
| Signs, lanes, fewer left turns | 188 | 234 | 488 |

| Rule written before the test | Result | |
|---|---|---|
| Busy: signs and lanes at least 8% faster than the signs alone, and than the lanes alone | 7.6% (between 6.1 and 9.0) and 13.1% (between 10.2 and 16.4) | Failed, just below |
| Full: fewer left turns at least 2% faster | 1.9% slower (between -4.8 and 1.0) | Failed |
| Quiet: everything together at most 1% slower than phones only | 1.0% faster (between 0.8 and 1.2) | Passed |

In a busy city, signs and lanes together are the best I have: 23% fewer seconds than phones only. But each kind of day has its own answer:

- **When the city is full, lending lanes hurts.** Both sides of the road are full, so the side that lends its lane loses as much as the other gains. Only sharing the traffic still helps.
- **The left turns brought nothing.** My first trials had promised 9%, on six cities. A hundred cities say no.

## Level 10: three ideas from doctorates

**Protect the roads that block the others.** A full road is worse than a slow one: its queue reaches the crossroad behind it, and stops cars that go somewhere else. So [no light sends cars into a road that is almost full](urbaiq/protect.py).

**Say less** and **think of the drivers as a crowd.** With signs that change every five seconds, these two brought nothing in my trials. But real signs are often late. So here every driver follows signs [that show the city of five minutes ago](urbaiq/late.py), and everybody goes to the road that *was* empty. Two answers:

- **Say less:** when several turns are almost as good, the sign names them all, and the drivers spread by themselves.
- **The crowd:** the city imagines the next ten minutes, sees where the crowd would wait, changes the signs, and starts again, four times. It does not know where anybody goes: it guesses, from the turns that the cameras count.

Seconds that a car needs to cross a busy city when everybody follows the signs, on 100 new cities:

| The signs | Seconds |
|---|---|
| Live | 248 |
| 5 minutes late, naming the best turn | 369 |
| 5 minutes late, saying less | 301 |
| **5 minutes late, imagining the crowd** | **292** |

| Rule written before the test, each on 100 new cities | Result | |
|---|---|---|
| Protect, in a full city: at least 1% faster than max pressure | 0.2% slower (between -0.8 and 0.4) | Failed |
| Say less, with late signs: at least 10% faster | 17.6% (between 15.7 and 19.4) | Passed |
| The crowd, with late signs: at least 10% faster | 19.6% (between 17.4 and 21.9) | Passed |

**Late information is dangerous when everybody obeys it:** the city becomes 48% slower than with live signs. Both answers win back more than half of the loss. Imagining the crowd is the best, but saying less is almost as good, and it is only one line on a sign: *left or straight on, both are fine*.

Protecting full roads brought nothing. In these cities the longest queues are at the doors, before the first crossroad, so there is little left to protect inside.

## Level 11: real streets, in Maârif

Everything so far happened in an invented grid. This is [a real part of Maârif](maps/maarif.osm.xml), in Casablanca, around Boulevard Brahim Roudani: its streets, one-ways, lanes and forbidden turns, from OpenStreetMap.

The map has only **one crossroad with lights**. So here the lights of UrbaIQ have little to do, and the signs of level 8 work alone. [The traffic is invented](urbaiq/street.py): nobody gave me counts. Drivers cross the neighbourhood from one edge of the map to another. Without help, they take the way that is fastest when the streets are empty.

![The same hour in Maârif: first the boulevard and the small streets are full, then the traffic is shared](docs/maarif.svg)

*One of the worst hours, chosen to show the idea. The averages are below. Map © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright).*

Averages over 100 new hours of each kind:

| Who guides the drivers | Busy: seconds | Busy: metres in small streets | Quiet: seconds |
|---|---|---|---|
| Nobody: the usual way | 309 | 384 | 130 |
| 30% have a phone | 199 | 449 | 131 |
| **30% have a phone, half of the others follow the signs** | **173** | 455 | **130** |
| Everybody has a phone | 185 | 502 | 132 |
| **Everybody follows the signs** | **159** | **440** | **130** |

| Rule written before the test | Result | |
|---|---|---|
| Busy, 30% phones: at least 8% faster with the signs | 11.0% (between 8.4 and 13.6) | Passed |
| Busy, signs for all against phones for all: at least 5% faster | 13.2% (between 12.2 and 14.3) | Passed |
| Busy, 30% phones: at most 10% more metres in small streets with the signs | 1.3% more | Passed |
| Quiet, 30% phones: at most 1% slower with the signs | 0.2% faster (between 0.1 and 0.3) | Passed |

In the invented grid, thinking of everybody instead of each driver was worth only 2%. In real streets it is worth **13%**: a real neighbourhood has a few boulevards that everybody wants and many small streets around them, so the choice of each driver costs more to the others. The signs also send fewer cars into small streets than phones do.

## What the maths says

I read the research on traffic after level 4, and it explained several of my results. **[MATHS.md](MATHS.md)** goes level by level, with the doctorates on each question.

- **Why level 1 failed.** Max pressure is [proven](https://link.springer.com/10.1007/978-1-4614-6243-9_2) to keep the queues under control whenever any method can (in a simplified model where roads never fill up), using only the queues next to each intersection. There was little left for messages to win.
- **Why the neighbours can replace a camera.** Finding the traffic of a road that nobody counts, from the roads around it, is a [known problem](https://doi.org/10.1016/j.trb.2012.02.001) with exact answers. That research asks where to put the sensors. Here the sensors have failed, and the lights must go on.
- **Why more cars can mean less traffic.** A [measure in Yokohama](https://escholarship.org/uc/item/1b07t4q7) showed that a whole city has one curve between how full it is and how well it flows. My city has it too: with 36 intersections, about 10,700 cars arrive per hour when 13,000 want to cross, and no more when 16,000 do.

## What did not work

- **Districts that close their doors when they are full.** Research does this with success at [the edge of crowded zones](https://arxiv.org/abs/2210.10453). I tried four simple versions, on four hours each, with 11,000 and 14,000 cars per hour. None beat max pressure, and the strictest one doubled the travel time. My zones may be too small, only nine intersections.

- **Guessing the hidden queues.** A small neural network learned to guess them from the messages, and its guesses were decent. But when it guessed a queue too small, it stopped serving it, the queue grew, and it never found out.
- **Holding the green for a group of cars that a neighbour announces.** Slightly worse than not holding it.
- **A blind brain that always takes its favourite light.** It never changed it, and cars waited 22 minutes. It now keeps a little chance in its choices, and a clock that says how long each side has waited.

## Limits

- It is a simulation of a regular grid, with invented traffic, no pedestrians, no buses and no accidents.
- Messages can be lost, but never late, wrong, or sent by somebody who lies.
- The usual flow of a road and the share of cars that turn were set by hand for this city.
- The faults are simple. A camera that miscounts a little would be harder to catch.
- In level 7, drivers keep the way they had planned. Real ones would move to the road with three lanes. The tide only goes between west and east, and only these roads lend lanes.
- In level 8, drivers who follow no guide never leave the closest way, even in a jam. Real ones learn, so the real gain would be smaller. A sign here names 16 exits: a real one would have to group them.
- In level 9, nothing was tested with broken cameras: the signs and the lanes count every car.
- In level 10, everybody obeys the signs, and the delay is always five minutes. How fast roads empty was set by hand for these cities.
- In level 11, the streets are real but the traffic is not: how many cars, from where, and to where, was invented. Nobody parks, crosses on foot or takes a bus. At crossroads without lights, a car stuck for two minutes is lifted out of the knot: 9% of the cars when nobody is guided, 0.5% with phones and signs.

## Next

A bigger part of Casablanca, with more lights, so that the lights, the signs and the broken cameras can work together. And real counts of cars, if a city shares them.

## Run it

```bash
pip install -r requirements.txt
python -m pytest
python -m urbaiq.learn border 0      # level 1: one training
python -m urbaiq.compare results 40  # level 1: every method on the same hours
python -m urbaiq.resist results 100  # level 2: more and more broken cameras
python -m urbaiq.trust results 60    # level 3: cameras that lie
python -m urbaiq.whole results 60    # level 4: everything together
python -m urbaiq.district results 200  # level 5: a silent district
python -m urbaiq.lost results 100    # level 6: lost messages
python -m urbaiq.tides results 60 usual  # level 7: lanes that change direction
python -m urbaiq.share results 100 busy  # level 8: signs that share the traffic
python -m urbaiq.plan results 100 busy   # level 9: signs and lanes together
python -m urbaiq.late results 100        # level 10: signs that are late
python -m urbaiq.protect results 100     # level 10: roads that block the others
python -m urbaiq.street results 100 busy # level 11: real streets
```

The full numbers are on the branches [`results`](../../tree/results), [`results-resist`](../../tree/results-resist), [`results-trust`](../../tree/results-trust), [`results-whole`](../../tree/results-whole), [`results-district`](../../tree/results-district), [`results-lost`](../../tree/results-lost), [`results-tides`](../../tree/results-tides), [`results-share`](../../tree/results-share), [`results-plan`](../../tree/results-plan), [`results-ideas`](../../tree/results-ideas) and [`results-street`](../../tree/results-street).

MIT license.
