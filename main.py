#!/usr/bin/env python3
"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one snapshot JSON ({"snapshot_date": ..., "games": [...]}) and writes
a ranked list of at most 10 eligible game ids (visits < 25,000) most likely
to reach 100,000 visits within the 30 days after the snapshot.

Usage:  python3 main.py [input.json [output.json]]
With no arguments the entry reads the single *.in file under /input and
writes /output/<id>.out, which is how the grader invokes it.

Approach (fitted on the 12 public practice snapshots):
  * Week signal. The platform-wide drift -- total daily visits on the last
    day over the first day -- separates the week kinds cleanly in practice:
    no-breakout weeks sit at 0.93-0.99, quiet weeks at 1.17-1.22, normal
    weeks at 1.39-1.61, viral weeks at 1.78-2.42. Below 1.08 the week is
    treated as a no-breakout week and the answer is the empty list (an
    empty list scores 1 there and any pick scores 0). The same drift picks
    how many names to emit: quiet weeks have only 2-4 breakouts, so extra
    picks dilute the score; viral weeks have 11-18, so all 10 slots are used.
  * Per game. A log-linear fit of daily visits over the last up-to-7
    nonzero days gives a growth slope; the current level is the median of
    the last 3 nonzero days. The 30-day gain is forecast by growing that
    level at the fitted rate for PERSIST days and then holding it flat
    (growth bursts in the practice data do not last the whole month).
    The forecast is divided by the visits still needed to reach 100,000.
  * Spike trap. A one-day spike that fades (a day more than 4x the median
    of the rest, followed by days averaging under 0.8x the spike, or a lone
    last-day jump off a flat base) is not growth: such games are scored
    from their pre-spike baseline at slope 0.
  * Short histories are shrunk: a slope fitted on only a few days of a new
    launch is noisy, so it is scaled by nz / (nz + 4).
  * Staying power. The favorites share nudges the score: games whose
    visits convert to favorites more often keep growing longer.
"""

import json
import math
import os
import statistics
import sys

# --- fitted constants (tuned by grid search on the 12 practice snapshots) ---
SLOPE_CAP = 0.20      # fastest daily log-growth we trust
SLOPE_LO = -0.02      # mildest decline we project (faster falls are noise)
PERSIST = 14          # days the fitted growth rate is assumed to last
SHRINK = 4.0          # slope shrinkage for games with <= 5 nonzero days
Q_FAVR = 0.9          # exponent on the favorites-share quality factor
D_NONE = 1.08         # platform drift below this -> no-breakout week
D_QUIET = 1.30        # drift below this -> quiet week
D_VIRAL = 1.70        # drift at/above this -> viral week
K_QUIET = 2           # picks to emit on a quiet week (2-4 breakouts)
K_NORMAL = 5          # picks to emit on a normal week (4-8 breakouts)
K_VIRAL = 10          # picks to emit on a viral week (11-18 breakouts)
SCORE_FLOOR = 0.30    # a pick must score at least this
ELIGIBLE_MAX = 25000  # a game is eligible when visits < 25,000
TARGET = 100000       # breakout means reaching this many visits


def _median(values):
    return statistics.median(values) if values else 0.0


def _loglin_slope(xs, ys):
    """Least-squares slope of ys against xs (both already in log space)."""
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den <= 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def _week_drift(games):
    """Platform-wide drift: total daily visits, last day over first day."""
    if not games:
        return 0.0
    n = len(games[0].get("daily_visits") or [])
    if n == 0:
        return 0.0
    first = sum((g.get("daily_visits") or [0])[0] for g in games)
    last = sum((g.get("daily_visits") or [0])[-1] for g in games)
    return last / first if first > 0 else 0.0


def _game_features(game):
    """Extract the forecasting features of one eligible game."""
    daily = game.get("daily_visits") or []
    visits = game.get("visits") or 0
    nonzero = [v for v in daily if v > 0]
    nz = len(nonzero)

    # --- spike detection: one huge day that then fades ---
    spike = False
    if daily:
        peak = max(daily)
        peak_i = daily.index(peak)
        rest = [v for j, v in enumerate(daily) if j != peak_i]
        if peak > 4 * max(1.0, _median(rest)):
            if peak_i < len(daily) - 1:
                after = daily[peak_i + 1:]
                if after and sum(after) / len(after) < 0.8 * peak:
                    spike = True
            else:
                # lone jump on the last day: trusted only if the days
                # just before it were already rising
                if _median(daily[-4:-1]) < peak / 4.0:
                    spike = True

    if spike:
        # score from the pre-spike baseline, flat
        before = [v for j, v in enumerate(daily)
                  if j < daily.index(max(daily)) and v > 0]
        level = _median(before) if before else _median(nonzero)
        slope = 0.0
    else:
        # log-linear growth slope over the last up-to-7 nonzero days
        pts = [(i, math.log(v)) for i, v in enumerate(daily) if v > 0][-7:]
        slope = _loglin_slope([p[0] for p in pts],
                              [p[1] for p in pts]) if len(pts) >= 2 else 0.0
        level = _median(nonzero[-3:]) if nonzero else 1.0

    if nz <= 2:
        # too little history to estimate a slope at all
        slope = 0.0
        level = _median(nonzero) if nonzero else 1.0

    favorites = game.get("favorites") or 0
    fav_share = favorites / visits if visits > 0 else 0.0
    return {
        "id": game.get("id"),
        "need": max(1, TARGET - visits),
        "nz": nz,
        "slope": slope,
        "level": level if level > 0 else 1.0,
        "fav_share": fav_share,
    }


def _predicted_gain(feat):
    """Forecast 30-day gain: grow `level` for PERSIST days, then flat."""
    slope = max(SLOPE_LO, min(SLOPE_CAP, feat["slope"]))
    if feat["nz"] <= 5:
        slope *= feat["nz"] / (feat["nz"] + SHRINK)
    rate = math.exp(slope)
    level = feat["level"]
    if abs(rate - 1.0) < 1e-9:
        grown = level * PERSIST
    else:
        grown = level * rate * (rate ** PERSIST - 1.0) / (rate - 1.0)
    flat = level * (rate ** PERSIST) * (30 - PERSIST)
    return grown + flat


def _score(feat):
    """Breakout score: forecast gain over visits still needed, quality-nudged."""
    ratio = _predicted_gain(feat) / feat["need"]
    quality = (feat["fav_share"] / 0.05) ** Q_FAVR if feat["fav_share"] > 0 else 0.0
    return ratio * quality


def rank_games(games):
    """Return the ranked list of game ids for one snapshot."""
    eligible = [g for g in games if (g.get("visits") or 0) < ELIGIBLE_MAX]
    if not eligible:
        return []

    drift = _week_drift(games)
    if drift < D_NONE:
        # a no-breakout week: the empty list is the only scoring answer
        return []
    if drift < D_QUIET:
        limit = K_QUIET
    elif drift < D_VIRAL:
        limit = K_NORMAL
    else:
        limit = K_VIRAL

    scored = []
    for game in eligible:
        feat = _game_features(game)
        scored.append((_score(feat), feat["id"]))
    # highest score first; id breaks ties so the output is deterministic
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for score, gid in scored[:limit] if score >= SCORE_FLOOR]


def _resolve_paths(argv):
    """Input/output paths: argv wins, else the /input + /output convention."""
    if len(argv) >= 3:
        return argv[1], argv[2]
    if len(argv) == 2:
        return argv[1], None
    input_dir = "/input"
    output_dir = "/output"
    if os.path.isdir(input_dir):
        ins = sorted(f for f in os.listdir(input_dir) if f.endswith(".in"))
        if ins:
            stem = ins[0][:-3]
            return os.path.join(input_dir, ins[0]), \
                os.path.join(output_dir, stem + ".out")
    # local fallback: a single *.in file next to the working directory
    local = sorted(f for f in os.listdir(".") if f.endswith(".in"))
    if local:
        stem = local[0][:-3]
        return local[0], stem + ".out"
    raise SystemExit("no input snapshot found")


def main(argv):
    in_path, out_path = _resolve_paths(argv)
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    games = snapshot.get("games") or []
    ranked = rank_games(games)
    if out_path is None:
        out_path = os.path.join(
            "/output",
            os.path.splitext(os.path.basename(in_path))[0] + ".out")
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"ranked": ranked}, fh)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
