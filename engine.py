"""Fearless Draft forecasting. Plain Python, no UI code."""
import random

ROLES = ["Top", "Jungle", "Mid", "Bot", "Support"]


def parse_pool(text):
    """'Azir, Orianna, azir' -> ['Azir', 'Orianna'] (best pick first)."""
    seen, pool = set(), []
    for name in (part.strip() for part in text.split(",")):
        if name and name.lower() not in seen:
            seen.add(name.lower())
            pool.append(name)
    return pool


def remaining(pool, used):
    used = {u.lower() for u in used}
    return [entry for entry in pool if _champion(entry).lower() not in used]


def _champion(entry):
    return entry[0] if isinstance(entry, tuple) else entry


def _weight(entry):
    return entry[1] if isinstance(entry, tuple) else 1


def _pick(options, rng):
    champions = [_champion(entry) for entry in options]
    weights = [_weight(entry) for entry in options]
    return rng.choices(champions, weights)[0]


def forecast(ours, theirs, used, next_game, best_of=5, bans=3, runs=3000, seed=1):
    """Chance that each of our player slots has no pool champion left, per game.

    Pool entries may be champion names or (name, game_count) pairs. Counted
    pools weight picks by games played; name-only pools use equal weights.
    """
    rng = random.Random(seed)
    games = range(next_game, best_of + 1)
    slots = list(ours)
    all_slots = list(dict.fromkeys([*ours, *theirs]))
    empty = {g: {slot: 0 for slot in slots} for g in games}
    for _ in range(runs):
        locked = {u.lower() for u in used}
        for g in games:
            targets = sorted({
                _champion(champion)
                for slot in slots
                for champion in remaining(ours[slot], locked)
            })
            banned = {c.lower() for c in rng.sample(targets, min(bans, len(targets)))}
            taken = locked | banned
            picked = set()
            order = [(side, slot, mine) for slot in all_slots
                     for side, mine in ((ours, True), (theirs, False))
                     if slot in side]
            rng.shuffle(order)
            for side, slot, mine in order:
                options = remaining(side[slot], taken | picked)
                if options:
                    picked.add(_pick(options, rng).lower())
                elif mine:
                    empty[g][slot] += 1
            locked |= picked
    return {g: {r: n / runs for r, n in empty[g].items()} for g in games}


def key_bans(theirs, used, top=5):
    """Opponent champions whose ban removes the most from their thinnest pool."""
    scored = []
    for role, pool in theirs.items():
        left = remaining(pool, used)
        for rank, entry in enumerate(left):
            champ = _champion(entry)
            score = (1 / (rank + 1)) / len(left)
            scored.append((score, champ, role, len(left) - 1))
    scored.sort(reverse=True)
    return [(c, r, n) for _, c, r, n in scored[:top]]
