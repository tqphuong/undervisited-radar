# Undervisited Radar — rank the next Roblox breakout

[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/tqphuong/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/tqphuong/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An entry for make.fun's **Undervisited Radar: Rank the Next Roblox
Breakout** bounty. `main.py` reads one snapshot of Roblox game records and
writes a ranked shortlist (at most 10) of the games under 25,000 visits most
likely to pass 100,000 visits within the next 30 days.

How it forecasts, in brief:

- **Week signal.** The platform-wide drift — total daily visits on the
  last day over the first — separates the week kinds: no-breakout weeks
  sit below ~1.0, quiet weeks near 1.2, normal weeks near 1.4–1.6, viral
  weeks above 1.7. Below 1.08 the answer is the empty list (the only
  scoring answer on a no-breakout week). The drift also sets how many
  names to emit: 2 on a quiet week, 5 on a normal week, 10 on a viral
  week, since extra picks dilute the score when few games break out.
- **Per game.** A log-linear fit of daily visits over the last up-to-7
  nonzero days gives a growth slope; the current level is the median of
  the last 3 nonzero days. The 30-day gain is forecast by growing that
  level at the fitted rate for 14 days and then holding it flat, divided
  by the visits still needed to reach 100,000, and nudged by the
  favorites share (games whose visits convert to favorites keep growing
  longer).
- **Spike trap.** A one-day spike that fades is not growth: such games are
  scored from their pre-spike baseline at slope 0. Slopes fitted on only
  a few days of a new launch are shrunk toward zero.

Run it locally:

```
python3 main.py <snapshot.json> <answer.json>
```

With no arguments it reads the single `*.in` file under `/input` and writes
`/output/<id>.out`, as the grader does. Pure standard library, deterministic,
about 0.05 s per snapshot.

- Local practice scores (kit checker, bar 0.4): **13/13 pass** — ex1 1.000,
  p01 0.613, p02 0.613, p03 0.469, p04 0.616, p05 0.553, p06 0.500,
  p07 0.585, p08 0.934, p09 0.756, p10–p12 1.000 (empty lists).
- My referral link: https://make.fun/r/3ccwy03x
