# The maths behind UrbaIQ

Traffic is a serious subject in mathematics, with its own doctorates. This page says which question each level of UrbaIQ touches, what is known, and what this project adds or does not add.

## 1. Which light should be green? (levels 1 to 4)

Think of each road as a queue. Max pressure gives the green to the movement with the largest

> pressure = cars waiting here − cars already waiting on the road after

Varaiya [proved](https://link.springer.com/10.1007/978-1-4614-6243-9_2) in 2013 that if any controller can keep the queues of a city from growing for ever, this one can too, while looking only at the queues next to each intersection. The proof follows the sum of the squares of all the queues and shows that it must come down when it is large (a Lyapunov function).

Doctorates: [Nilsson, Lund, 2019](https://lup.lub.lu.se/record/09c366e7-2e30-4a34-b424-2c16fa613260) proves a similar result for another local rule, and compares it with max pressure in a grid city. [Xu, Minnesota](https://conservancy.umn.edu/items/993052d6-3239-4091-a4c1-cc4c99c46ff0) brings max pressure closer to real streets, with buses.

**For UrbaIQ:** it explains why level 1 failed. When every camera works, there is little left for messages between intersections to win.

## 2. What happens on a road that nobody sees? (levels 2, 3 and 5)

Cars do not vanish. At every intersection,

> cars in = cars out

Enough counted roads give all the others. This is called flow observability. [Ng, 2012](https://doi.org/10.1016/j.trb.2012.02.001) finds how few sensors are needed, from the intersections alone.

Doctorates: [Salari, Calgary, 2019](https://prism.ucalgary.ca/handle/1880/111190) places sensors so that the city can still be read when some fail. [A dissertation at UC Irvine](https://its.uci.edu/?p=80342) finds unhealthy sensors by the way they break the conservation of cars.

**For UrbaIQ:** finding liars with the conservation of cars is a known idea. This project connects it to the lights: it measures what the city gains when the neighbours take over.

## 3. How does a queue move? (not used yet)

Seen from far, cars flow like a fluid whose speed depends on its density ρ:

> ∂ρ/∂t + ∂f(ρ)/∂x = 0

A queue is a shock wave of this equation (Lighthill, Whitham and Richards, 1955 and 1956).

Doctorates: [Delle Monache, Nice, 2014](https://theses.fr/2014NICE4056/abes) studies junctions and who should have priority. [Costeseque, Paris-Est, 2014](https://theses.fr/2014PEST1081/abes) uses Hamilton-Jacobi equations on networks. [Singh, Kaiserslautern, 2006](https://kluedo.ub.rptu.de/files/1772/thesis.pdf) chooses how to share traffic between roads.

**For UrbaIQ:** the simulator moves every car one by one, so this equation is not needed to run it. It would help to predict when a wave reaches the next light.

## 4. How many cars can a city hold?

[Geroliminis and Daganzo](https://escholarship.org/uc/item/1b07t4q7) measured in Yokohama that a large part of a city has one curve: more cars means more movement, up to a point. After it, more cars means less.

Doctorates: [Geroliminis, Berkeley, 2007](https://escholarship.org/uc/item/5wg9j6z7) on this curve. [Ramezani, EPFL, 2014](https://infoscience.epfl.ch/record/203612) on holding cars at the edge of a full zone. [Saeedmanesh, EPFL, 2018](https://infoscience.epfl.ch/entities/publication/a077f945-6491-4e20-9c1e-b775e3d1b0ff/thesisdetails) on cutting a city into good zones.

**For UrbaIQ:** my city also stops gaining when more cars come. Holding cars at the edge of districts did not help in my trials.

## 5. Can closing a road help everybody?

Yes. Every driver takes the way that is best for himself, and the result can be worse for all (Braess, 1968).

Doctorate: [Roughgarden, Cornell, 2002](https://www.timroughgarden.org/papers/thesis.pdf) measures how much selfish choices cost. He also showed that finding which roads to close is [hard even for a computer](https://www.cs.cornell.edu/timr/papers/nd_hard_full.pdf).

**For UrbaIQ:** I tried it on 12 random model cities where drivers choose their way. Closing the best roads saved 0.5% at most, and often nothing.

## 6. Who gets the lane in the middle? (level 7)

The time lost on a road climbs with the fourth power of how full it is (the BPR curve, 1964):

> time = free time × (1 + 0.15 × (cars / capacity)⁴)

So a lane is worth far more on the full side than on the empty one. [Wollenstein-Betech and others, 2021](https://arxiv.org/abs/2107.06937) choose the best lanes to turn in a whole network. [Hausknecht and others, 2011](https://www.cs.utexas.edu/~chiu/papers/Hausknecht11Dynamic-original.pdf) already let lanes follow the traffic live.

**For UrbaIQ:** lending lanes is a known idea, and so is doing it live. The question here is another one: does it still work **when cameras are broken**, if the roads decide together? In my tests, yes: they are 44% faster than roads that decide alone.

## 7. Who should go left, and who should go right? (level 8)

Wardrop named the two sides of this question in 1952. **User equilibrium:** no driver can gain by changing his way. This is what phones lead to. **System optimum:** the total time of everybody is the smallest. The gap between the two is the price of anarchy.

To move from the first to the second, each driver should see not only the time of a road, but also what he costs to the others:

> cost shown = time + cars on the road × how much one more car slows them

UrbaIQ uses a simple version: each car already on a road counts for three more seconds.

Known work: [Zaidi, Kulcsár and Wymeersch, 2016](https://research.chalmers.se/en/publication/512008) guide cars and lights together, with the rules of communication networks. [Han and others](https://arxiv.org/abs/1809.05933) study electronic signs over many days, and warn that they can make things worse in the long run, because drivers adapt.

**For UrbaIQ:** the price of anarchy is small in my cities, 1.9%. The big gain is somewhere else: signs reach the drivers that phones do not.

## 8. Can the plan be smarter? (level 9)

What other doctorates suggest for a city that guides its drivers, and what happened when I tried it.

| Idea | Where it comes from | In my cities |
|---|---|---|
| Announce what **will** happen, not what is happening. Good advice is a fixed point: the forecast must stay true after the drivers react to it | [Bottom, MIT, 2000](https://dspace.mit.edu/bitstream/1721.1/31095/2/48246572-MIT.pdf) and [Kaysi, MIT](https://dspace.mit.edu/server/api/core/bitstreams/fb7c6d85-67aa-40b5-acaf-b90148ea8b82/content) | No clear gain (between 0 and 1% in trials). Another [study](https://arxiv.org/abs/2105.11790) says why: jams from old information appear when the delay is long, and my signs change every five seconds |
| Guide only some drivers, and choose their way knowing that the others are selfish (Stackelberg routing) | [Roughgarden, Cornell, 2002](https://www.timroughgarden.org/papers/thesis.pdf), then [Swamy](https://math.uwaterloo.ca/~cswamy/papers/stackelberg-journ.pdf) | Already half true: 35% of drivers who listen are enough. Asking them to compensate more for the others brought nothing |
| Change the roads and the ways at the same time | [Wollenstein-Betech and others](https://par.nsf.gov/servlets/purl/10382023) | The best result in a busy city, but it does not help when the city is full: level 9 |
| Turn left less often when the city is full | [DePrator, Hitchcock and Gayah](https://pure.psu.edu/en/publications/improving-urban-street-network-efficiency-by-prohibiting-conflict/) | No gain in level 9, on 100 cities |

## 9. Three more ideas from doctorates (level 10)

- **Say less.** In [information design](https://www.ideals.illinois.edu/items/136497) (Massicot, Illinois, 2025), a city chooses what it reveals, because telling everything to everybody is not always best. *In my cities:* no gain with live signs, 17.6% with signs that are five minutes late.
- **Drivers as a crowd.** In mean field games, each driver reacts to the crowd, and the crowd is made of drivers. Two questions are solved together: forward in time, *where will the crowd be?* and backward in time, *what is the best way from there?* A good plan answers both at once. [Cabannes, Berkeley, 2022](https://digitalassets.lib.berkeley.edu/techreports/ucb/incoming/EECS-2023-52.pdf) proposes them for navigation apps at the size of a city. *In my cities:* no gain with live signs, 19.6% with late ones.
- **Jams that block the road behind.** [Vargas Koch, Aachen, 2020](https://publications.rwth-aachen.de/record/807846) studies flows that change over time, where a full road blocks the one before it. *In my cities:* closing the door of full roads brought nothing.
