"""Scoring: kill/hit/survival awards and ranking (catalog 13 section 2 - FACT).

SCORING enum 0=BASIC,1=STANDARD,2=GREEDY.  Amounts are byte-exact:
kill +4000 BASIC / +500 else; self -1500; teammate -2000; survival pool
players*1000 (BASIC) / 5000 flat (else); enemy shield hit = 2*damage points.
The per-hit tank-damage->points multiplier is BLOCKED (in a BCD wrapper);
reconstructed as 1.0 (points == damage), flagged below.
"""
from . import constants as C

HIT_POINT_MULT = 30    # FACT (VERIFY_FIXES.md 1c): a normal enemy-tank hit awards
#   30 * damage.  Disassembled FUN_4098_0308: the enemy branch loads mov ax,0x1e
#   (=30) and __lmul's it by damage.  The catalog tag "BLOCKED / in the BCD wrapper"
#   was wrong - it is a plain immediate at fn offset 0x51.  (The shield branch is
#   the separate 2x, SCORE_SHIELD_HIT_MULT.)  Prior port used 1.0 -> 30x too low.


def _award(tank, amount):
    """Credit an award to spendable cash (tank.cash, the binary's +0xbe) AND, as a
    PORT RECONSTRUCTION, the ranking total (tank.score).  The binary's award path
    writes ONLY +0xbe (FUN_2089_0166; VERIFY_FIXES.md 1f - there is no +0xba store
    in the award path, so the earlier "credits both money objects" note was wrong).
    The port also bumps tank.score so non-GREEDY ranking reflects total-earned
    rather than earned-minus-shopping - a defensible reconstruction of intent, not
    the binary's literal behaviour.  Cash floors at 0; no upward ceiling.  (The
    prior port routed awards to score ONLY, so cash never grew -> the "earn $0"
    bug.)"""
    tank.score += amount
    tank.cash = max(0, tank.cash + amount)


def friendly(state, a, b):
    """FUN_3a16_198d contract: same team / self = friendly (returns 0)."""
    if a is b:
        return True
    if state.cfg.team_mode != C.TEAM_NONE and a.team_id == b.team_id:
        return True
    return False


def award_kill(state, killer, victim):
    """FUN_4098_0263."""
    if killer is None:
        return
    if friendly(state, killer, victim):
        _award(killer, C.SCORE_SELF_KILL if killer is victim else C.SCORE_TEAMMATE_KILL)
    else:
        bonus = C.SCORE_KILL_BASIC if state.cfg.scoring == C.SCORING_BASIC else C.SCORE_KILL_STD
        _award(killer, bonus)


def award_hit(state, attacker, victim, damage, shield_hit):
    """FUN_4098_0308.  BASIC awards nothing per hit."""
    if attacker is None or damage <= 0:
        return
    if state.cfg.scoring == C.SCORING_BASIC:
        return
    if friendly(state, attacker, victim):
        # Friendly-fire penalty = -15*damage, IDENTICAL for normal and shield hits.
        # Byte-verified in SCORCH_FP.EXE FUN_4098_0308 (file 0x37688): the friendly
        # branch at +0x85 does `mov dx,0xffff; mov ax,0xffe2` (dx:ax = -30) ->
        # __lmul(0:17a6) by the damage in cx:bx -> __ldiv(0:1816) by the pushed 2
        # = -30*damage/2 = -15*damage.  The normal-hit friendly branch (+0x6b,
        # param_7==0) and the shield-hit friendly branch (param_7==1, decompile
        # FUN_4098_0308.c:41-47) execute the SAME code -> NO normal-vs-shield split.
        # The prior -1*damage shield case came from VERIFY_FIXES.md offsets that did
        # not reproduce (a cmp sequence, not the immediates); it was a bug.
        _award(attacker, -15 * int(damage))
    elif shield_hit:
        _award(attacker, C.SCORE_SHIELD_HIT_MULT * int(damage))
    else:
        _award(attacker, int(damage * HIT_POINT_MULT))


def survival_award(state):
    """FUN_4098_00f3: end-of-round survival pool."""
    alive = [t for t in state.tanks if t.alive]
    if not alive:
        return
    if state.cfg.scoring == C.SCORING_BASIC:
        pool = len(state.tanks) * C.SCORE_SURVIVAL_BASIC_PER
    else:
        pool = C.SCORE_SURVIVAL_STD

    if state.cfg.team_mode == C.TEAM_NONE:
        for t in alive:
            t.win_counter += 1
            _award(t, pool)
    else:
        team = alive[0].team_id
        members = [t for t in state.tanks if t.team_id == team]
        share = pool // max(1, len([t for t in members if t.alive]))
        for t in members:
            if t.alive:
                t.win_counter += 1
                _award(t, share)
            else:
                _award(t, share // 2)                 # dead teammate gets half


def net_worth(state, tank):
    """GREEDY ranking key (FUN_3a16_0819): cash + sum(held stock value).
    Stock value uses the sell-back depreciation (0.80 * live per-unit price)."""
    total = tank.cash
    for slot, qty in enumerate(tank.inventory):
        if qty > 0:
            per_unit = state.economy.unit_price(slot) * C.SELLBACK_MULT_NORMAL
            total += int(qty * per_unit)
    return total


def rank(state):
    """FUN_3a16_0c71: non-GREEDY by score; GREEDY by net worth (desc)."""
    if state.cfg.scoring == C.SCORING_GREEDY:
        key = lambda t: net_worth(state, t)
    else:
        key = lambda t: t.score
    return sorted(state.tanks, key=key, reverse=True)
