"""Random number generator wrapper.

The original RNG (FUN_3bf9_0004 seed, FUN_3bf9_048b/_0165/_01d5 draws) is a
seeded generator; FUN_3bf9_048b returns a value in [0, arg).  The exact LCG
constants were not isolated, so this wraps Python's Mersenne Twister with the
same call interface.  RECONSTRUCTED generator, faithful interface.
"""
import random


class Rng:
    def __init__(self, seed=None):
        self._r = random.Random(seed)

    def seed(self, seed):                       # FUN_3bf9_0004
        self._r.seed(seed)

    def pick(self, n):                          # FUN_3bf9_048b: rand in [0, n)
        if n <= 0:
            return 0
        return self._r.randrange(n)

    def chance(self, num, den):                 # num/den probability
        return self._r.randrange(den) < num

    def shuffle(self, items):
        self._r.shuffle(items)

    def uniform(self, a, b):
        return self._r.uniform(a, b)

    def roulette(self, weights):                # FUN_3bf9_0165 normalized pick
        total = sum(weights)
        if total <= 0:
            return self._r.randrange(len(weights))
        t = self._r.uniform(0, total)
        acc = 0.0
        for i, w in enumerate(weights):
            acc += w
            if t <= acc:
                return i
        return len(weights) - 1


# Module-level shared instance (the game uses one global RNG, seeded at boot).
rng = Rng()
