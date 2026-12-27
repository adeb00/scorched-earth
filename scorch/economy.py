"""Store / economy (catalog 08, catalog 13 section 4).

Integer side is FACT: 48-item base costs, bundle sizes, arms levels, the buy
handler (ARMS gate, debit, bundle add, demand bump, cap 99), sell-back
(0.80 / 0.65 FREE_MARKET of live per-unit price), the FREE_MARKET per-round
EMAs, and the repeated-use annuity.  Per-round cash interest is BLOCKED in the
binary (un-patched FP-emu escape) but EXISTS per the manual; reconstructed as
cash += round(cash*INTEREST_RATE) per round on the uncapped +0xbe cash object.
"""
from . import constants as C
from . import weapons


class Economy:
    def __init__(self, cfg):
        self.cfg = cfg
        self.n = weapons.NUM_ITEMS
        self.price = [it.cost for it in weapons.ITEMS]     # live per-bundle price (1210)
        self.demand_tally = [0] * self.n                   # 1214 buys since last round
        self.nobuy = [0] * self.n                          # 1218 no-buy streak
        self.demand_ema = [0.1] * self.n                   # 1222 (reset 0.1)
        self.ratio_ema = [0.1] * self.n                    # 121a (reset 0.1)
        self.available = [True] * self.n                   # 1216 arms-gated flag

    # ---- ARMS availability (FUN_26b3_00a4: item buyable iff arms_req <= ARMS) ----
    def refresh_availability(self):
        arms = self.cfg.ARMS
        useless = self.cfg.is_on("USELESS_ITEMS")
        for i, it in enumerate(weapons.ITEMS):
            ok = it.arms <= arms
            # USELESS_ITEMS OFF hides items that do nothing with these settings
            # (catalog 08 s.6; manual, Earth Disrupter and Smoke Tracer).
            if not useless and (it.name == "Earth Disrupter" and self.cfg.SUSPEND_DIRT <= 0
                                or it.name == "Smoke Tracer" and self.cfg.is_on("TRACE")):
                ok = False
            self.available[i] = ok

    def unit_price(self, slot):
        bundle = weapons.ITEMS[slot].bundle or 1
        return self.price[slot] / bundle

    # ---- BUY (FUN_1dbc_0364) ----
    def can_buy(self, tank, slot):
        """In stock, affordable, below the cap, and usable: a tank without wheels
        cannot buy fuel (SCORCH.DOC:L335-340)."""
        return bool(self.available[slot] and tank.cash >= self.price[slot]
                    and tank.inventory[slot] < C.INVENTORY_CAP
                    and (tank.mobile or slot != weapons.SLOT_FUEL))

    def buy(self, tank, slot):
        if not self.can_buy(tank, slot):
            return False
        tank.cash -= self.price[slot]
        self.demand_tally[slot] += 1                        # bump demand (not price)
        if slot == weapons.SLOT_PARACHUTE and tank.inventory[slot] == 0:
            tank.parachute_deployed = True      # switched off when the last one was used
        tank.inventory[slot] += weapons.ITEMS[slot].bundle
        if tank.inventory[slot] > C.INVENTORY_CAP:
            tank.inventory[slot] = C.INVENTORY_CAP
        return True

    # ---- SELL (FUN_40f5_0005 / _02bc) ----
    def sell(self, tank, slot, qty):
        qty = min(qty, tank.inventory[slot])
        if qty <= 0:
            return 0
        mult = (C.SELLBACK_MULT_FREEMARKET if self.cfg.is_on("FREE_MARKET")
                else C.SELLBACK_MULT_NORMAL)
        bundle = weapons.ITEMS[slot].bundle or 1
        offer = round(self.price[slot] * qty * mult / bundle)
        tank.inventory[slot] -= qty
        self.credit(tank, offer)
        return offer

    # ---- cash credit (+0xbe; no upward ceiling in the binary) ----
    def credit(self, tank, amount):
        # The +0xbe spendable-cash object has NO cap.  The prior cash_ceiling
        # (=INITIAL_CASH) was the health-max field +0xa6 misread as a cash ceiling
        # (port/RECOVERED_CASH.md); with INITIAL_CASH=0 it clamped every credit
        # back to 0, so sell-backs and any award routed here vanished.  Floor at 0.
        tank.cash = max(0, tank.cash + amount)

    # ---- per-round FREE_MARKET recompute (FUN_34e0_035e) ----
    def market_update(self, num_players):
        if not self.cfg.is_on("FREE_MARKET"):
            return
        w = 0.7
        for i, it in enumerate(weapons.ITEMS):
            if not self.available[i]:
                continue
            buys = self.demand_tally[i]
            self.nobuy[i] = 0 if buys else self.nobuy[i] + 1
            # demand EMA = 0.7*prev + 0.3*buys/players
            self.demand_ema[i] = (1 - w) * buys / max(1, num_players) + self.demand_ema[i] * w
            # ratio EMA = 0.7*prev + 0.3*(price/base)^2/10
            base = it.cost or 1
            ratio = (self.price[i] / base) ** 2 / 10.0
            self.ratio_ema[i] = self.ratio_ema[i] * w + (1 - w) * ratio
            # new price = round(price * (1 + 0.05*(demand - ratio)))
            self.price[i] = round(self.price[i] *
                                  (1 + C.FREE_MARKET_PRICE_STEP *
                                   (self.demand_ema[i] - self.ratio_ema[i])))
            self.price[i] = max(1, self.price[i])
            self.demand_tally[i] = 0

    # ---- repeated-use item annuity (FUN_1dbc_0105) ----
    def annuity_price(self, slot, rounds_remaining):
        r = self.cfg.INTEREST_RATE
        base = weapons.ITEMS[slot].cost
        if r == 0 or rounds_remaining <= 0:
            return base
        factor = ((1 + r) - (1 + r) ** (-rounds_remaining)) / r
        return round(base * factor)

    def update_repeated_use(self, rounds_remaining):
        """Auto Defense is the repeated-use item; amortize over rounds left."""
        slot = weapons.SLOT_AUTO_DEFENSE
        self.price[slot] = self.annuity_price(slot, rounds_remaining)

    # ---- per-round banked-cash interest accrual ----
    def accrue_interest(self, tanks):
        """Manual job (a) for INTEREST_RATE: banked cash earns interest each round.

        RECONSTRUCTED.  The accrual SITE is BLOCKED -- it lives in one of the ~48
        un-patched FP-emulator escapes (it needs `cash * rate` in the FPU), so no
        lifted C performs it.  The earlier "proven absent" claim was WRONG: the
        manual (SCORCH.DOC "Interest Rate", p.42) is explicit the feature exists
        ("If you start a round with unspent money in the bank, then you will earn
        interest on that money"), and the RE notes forbid coding "no interest"
        (catalog 08_store.md:165; 13_rounds_scoring_shop.md:251-255;
        port/RECOVERED_CASH.md:412-413).

        RATE = config INTEREST_RATE (default 0.05; byte-exact: double DAT_5f38_5190
        @file 0x5af10 = 0x3FA999999999999A = 0.05, 08_store.md:151).  Form per the
        manual directive (08_store.md:165): `cash += round(cash * rate)`.  Routed
        through `credit`, which has NO upward ceiling -- the prior +0xa6/+0xa8
        "INITIAL_CASH ceiling" was the HEALTH-field misread (RECOVERED_CASH.md
        section 6.3); cash (+0xbe) is uncapped.  The exact FP form (`cash*(1+r)` vs
        `cash + round(cash*r)`) and rounding stay unconfirmed (BLOCKED site)."""
        rate = self.cfg.INTEREST_RATE
        if rate == 0:
            return
        for t in tanks:
            if not getattr(t, "alive", True):       # surviving players only (manual)
                continue
            if t.cash > 0:
                self.credit(t, round(t.cash * rate))
