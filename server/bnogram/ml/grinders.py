"""Grinder scales, grind size <-> dial position, personal calibration and the espresso coach.

A faithful port of the page's model.js (tests/test_parity.py checks the two agree), so a
number given by the page and by the server is the same number.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Callable, Iterable, Sequence

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def num(s: object) -> float:
    """Parse a dial value typed by a person: Arabic digits and an Arabic decimal comma are fine."""
    t = str(s).translate(_AR_DIGITS).replace("٫", ".").replace(",", ".").strip()
    m = re.match(r"^[+-]?(\d+(\.\d*)?|\.\d+)", t)
    return float(m.group(0)) if m else math.nan


def _js_round(x: float) -> int:
    return math.floor(x + 0.5)          # Math.round: halves go up, as in the page


def _whole(x: float) -> str:
    return str(_js_round(x))


def _ode_f(x: float) -> str:
    i = max(0, _js_round(x))
    r = i % 3
    return str(1 + (i - r) // 3) + (f".{r}" if r else "")


def _ode_p(s: object) -> float:
    v = num(s)
    n = math.floor(v + 1e-6)
    return (n - 1) * 3 + min(2, _js_round((v - n) * 10))


def _half_f(x: float) -> str:
    v = _js_round(x * 2) / 2
    return str(int(v)) if v == int(v) else str(v)


def _kultra_f(x: float) -> str:
    return f"{_js_round(x) / 10:.1f}"


@dataclass(frozen=True)
class Grinder:
    id: str
    name: str
    a: float                 # dial position at 400 microns
    b: float                 # dial position at 700 microns
    lo: float
    hi: float
    major: float
    unit_ar: str
    step: float = 1.0
    espresso: float | None = None   # a sensible first espresso setting, when the grinder can grind for espresso
    um_espresso: float | None = None
    fmt: Callable[[float], str] = field(default=_whole, repr=False, compare=False)
    parse: Callable[[object], float] = field(default=num, repr=False, compare=False)

    @property
    def um(self) -> float:          # microns per dial step
        return 300.0 / (self.b - self.a)

    @property
    def um_e(self) -> float:
        return self.um_espresso or self.um

    def x2u(self, x: float) -> float:
        return 400 + (x - self.a) * self.um

    def u2x(self, u: float) -> float:
        return self.a + (u - 400) / self.um

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "unit": self.unit_ar, "step": self.step, "lo": self.lo, "hi": self.hi,
                "espresso": self.espresso is not None, "microns_per_step": round(self.um, 2)}


def _g(id, name, a, b, lo, hi, mj, u, *, st=1.0, esp=None, umE=None, kind="whole"):
    f, p = {"whole": (_whole, num), "half": (_half_f, num), "ode": (_ode_f, _ode_p),
            "kultra": (_kultra_f, lambda s: num(s) * 10)}[kind]
    return Grinder(id, name, a, b, lo, hi, mj, u, st, esp, umE, f, p)


GRINDERS: tuple[Grinder, ...] = (
    _g("df54", "DF54", 34, 67, 0, 90, 10, "علامة", st=.5, esp=12, kind="half"),
    _g("df64g2", "DF64 Gen 2", 23, 53, 0, 90, 10, "علامة", st=.5, esp=11.5, kind="half"),
    _g("df64v", "DF64V", 30, 59, 0, 90, 10, "علامة", st=.5, esp=17, kind="half"),
    _g("ode2", "Fellow Ode Gen 2", 4.3, 14.4, 0, 30, 3, "نقرة", kind="ode"),
    _g("ode1", "Fellow Ode Gen 1", -5.3, 5.3, 0, 30, 3, "نقرة", kind="ode"),
    _g("c40", "Comandante C40", 15, 25, 0, 40, 5, "نقرة", esp=10),
    _g("c3", "Timemore C3", 11, 18, 0, 25, 5, "نقرة"),
    _g("c2", "Timemore C2", 13, 22, 0, 30, 5, "نقرة"),
    _g("kultra", "1Zpresso K-Ultra", 53, 92, 0, 100, 10, "نقرة", esp=37, kind="kultra"),
    _g("k6", "KINGrinder K6", 48, 82, 0, 160, 20, "نقرة", esp=33),
    _g("encore", "Baratza Encore", 7, 18, 0, 40, 5, "درجة"),
    _g("encoreesp", "Baratza Encore ESP", 15, 25, 0, 40, 5, "درجة", esp=8, umE=12),
)
BY_ID = {g.id: g for g in GRINDERS}
DF54 = BY_ID["df54"]


def custom(name: str, usual: float, um: float) -> Grinder:
    """A grinder not in the list: the person gives the V60 setting they usually use and microns per step."""
    if not (um > 0 and usual > 0):
        raise ValueError("usual and um must be positive")
    return _g("other", name or "مطحنتي", usual - 200 / um, usual + 100 / um, 0,
              max(20, math.ceil(usual * 2 / 10) * 10), 10, "رقم", st=.5, esp=max(1, usual * .25), kind="half")


# Measured size (D32, mm) <-> microns on the published scale. Fitted on 16 real phone photos of a DF54 at 20, 40, 60, 80.
K = (.451643, .0109677, -2.47710e-5)


def size_at(u: float) -> float:
    s = DF54.u2x(u)
    return K[0] + K[1] * s + K[2] * s * s


def u_of(d32: float) -> float:
    disc = max(0.0, K[1] * K[1] - 4 * K[2] * (K[0] - d32))
    s = (-K[1] + math.sqrt(disc)) / (2 * K[2])
    return DF54.x2u(max(-8.0, min(120.0, s)))


def sd_of(n: int) -> float:
    """Microns: counting error for n grains plus a fixed part."""
    return math.hypot(773 / math.sqrt(max(20, n)), 12)


ROAST = {"light": {"ar": "فاتح", "u": 555.0}, "medium": {"ar": "متوسط", "u": 600.0}, "dark": {"ar": "غامق", "u": 645.0}}
ROAST_ORDER = ("light", "medium", "dark")


def roast_of(L: float) -> str:
    return "light" if L > 42 else "medium" if L > 31 else "dark"


def target_microns(p: dict[str, float]) -> float:
    """V60 target size from roast probabilities: the expected value, so an unsure reading lands between two roasts."""
    t = sum(p.get(k, 0.0) for k in ROAST_ORDER)
    if t <= 0:
        return ROAST["medium"]["u"]
    return sum(ROAST[k]["u"] * p.get(k, 0.0) for k in ROAST_ORDER) / t


@dataclass
class Fit:
    m: tuple[float, float]
    v: tuple[float, float, float]


def line(obs: Iterable[dict], p: Sequence[float], s: Sequence[float]) -> Fit:
    """Two-parameter Bayesian line y = m0 + m1*x with prior mean p and sd s. obs: {x, y, w}."""
    a, b, c = 1 / s[0] ** 2, 0.0, 1 / s[1] ** 2
    r, q = p[0] * a, p[1] * c
    for o in obs:
        w = o["w"]
        a += w
        b += w * o["x"]
        c += w * o["x"] * o["x"]
        r += w * o["y"]
        q += w * o["x"] * o["y"]
    D = a * c - b * b
    return Fit(((c * r - b * q) / D, (a * q - b * r) / D), (c / D, -b / D, a / D))


@dataclass
class Unit:
    """Where this person's grinder really sits, learnt from their measured grounds."""
    grinder: Grinder
    fit: Fit
    n: int

    @property
    def shift(self) -> float:
        return self.fit.m[0] / self.grinder.um

    def dial(self, u: float) -> float:
        return self.grinder.u2x(600 + self.fit.m[0] + self.fit.m[1] * (u - 600) / 100)

    def sd(self, u: float) -> float:
        z = (u - 600) / 100
        v = self.fit.v
        return math.sqrt(max(0.0, v[0] + 2 * z * v[1] + z * z * v[2])) / self.grinder.um


def unit(g: Grinder, cal: Iterable[dict] | None) -> Unit:
    """cal: [{x: dial used, D: measured D32 in mm, n: grains counted}]."""
    cal = list(cal or [])
    obs = [{"x": (u_of(c["D"]) - 600) / 100, "y": g.x2u(c["x"]) - 600, "w": 1 / sd_of(c["n"]) ** 2} for c in cal]
    return Unit(g, line(obs, (0, 100), (60, 12)), len(cal))


# Espresso. Log of shot time at the target weight falls 1.17% per micron (270 real shots); repeats of one setting scatter 18%.
SL, NOISE = -.0117, .18


def _phi(z: float) -> float:
    t = 1 / (1 + .2316419 * abs(z))
    d = .3989423 * math.exp(-z * z / 2)
    p = d * t * (.3193815 + t * (-.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274))))
    return 1 - p if z > 0 else p


def fix_t(s: dict, Y: float) -> float:
    return s["t"] * Y / s["y"]


def coach(shots: Sequence[dict], o: dict) -> dict:
    """shots: [{x: dial, t: seconds, y: grams out, skip?}], o: {um, T, Y, st, x0, s0}. Same rules as the page."""
    b0 = SL * o["um"]
    ok = [s for s in shots if o["Y"] * .75 < s["y"] < o["Y"] * 1.35 and s["t"] > 5 and not s.get("skip")]
    if not ok:
        return {"v": "start", "x": o["x0"], "n": 0, "sd": o["s0"]}
    c = sum(s["x"] for s in ok) / len(ok)
    Z = [{"x": s["x"] - c, "y": math.log(fix_t(s, o["Y"]) / o["T"]), "w": 1.0} for s in ok]
    sg = NOISE
    F = None
    r: list[float] = []
    for _ in range(6):
        for z in Z:
            z["w"] = z["k"] = z.get("q", 1) / (sg * sg)
        F = line(Z, (b0 * (c - o["x0"]), b0), (abs(b0) * o["s0"], abs(b0) * .22))
        r = [z["y"] - F.m[0] - F.m[1] * z["x"] for z in Z]
        for z, ri in zip(Z, r):
            z["q"] = 5 / (4 + (ri / sg) ** 2)
        sg = math.sqrt((8 * NOISE ** 2 + sum(z["q"] * ri ** 2 for z, ri in zip(Z, r))) / (8 + len(Z)))
        sg = max(.05, sg)
    if F is None:
        raise ValueError("no fit")
    m1 = min(F.m[1], b0 * .4)
    ideal = c - F.m[0] / m1
    dx = ideal - c
    sd = math.sqrt(max(1e-6, F.v[0] + 2 * dx * F.v[1] + dx * dx * F.v[2])) / abs(m1)
    last = ok[-1]
    gap = ideal - last["x"]
    p = _phi((abs(gap) - .5) / sd)
    odd = len(ok) > 2 and abs(r[-1]) > 2 * sg
    far = 4 / max(1, o["um"] / 9) if len(ok) == 1 else 99
    to = last["x"] + max(-far, min(far, gap))
    q = o["st"]
    X = _js_round(to / q) * q
    if abs(gap) < .6 or X == last["x"]:
        v = "keep" if (sd < 1.15 or len(ok) > 3) else "repeat"
    else:
        v = "move" if p > .72 else "repeat"
    if odd and v != "keep":
        v = "repeat"
    return {"v": v, "x": X if v == "move" else last["x"], "ideal": ideal, "sd": sd, "p": p, "n": len(ok), "odd": odd,
            "noise": sg, "dir": (gap > 0) - (gap < 0), "at": last["x"],
            "mean": o["T"] * math.exp(F.m[0] + F.m[1] * (last["x"] - c))}
