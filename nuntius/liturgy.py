"""Liturgical line of the masthead.

The reader's "Calendário Litúrgico" tags each celebration with its rank:
`[S]` solemnity, `[F]` feast, `[M]` memorial, `[m]` optional memorial,
`[prec.]` holy day of obligation, and "(omitida)" when it is not celebrated
that year. Sundays are untagged ("Segundo Domingo do Advento"); weekdays of
the season (ferias) are not in the calendar at all.

`masthead_line` picks the one celebration that wins today, following the
Table of Liturgical Days (General Norms for the Liturgical Year, n. 59):
the season's day is computed here from the Roman calendar and competes with
the calendar's events by rank. The winner is the masthead line. On privileged
weekdays (17-24 December, the Christmas octave, Lent) a memorial gives way to
the weekday and becomes a commemoration, printed on a second line. On a
Sunday of Ordinary or Christmas Time only a feast of the Lord (e.g. the
Transfiguration) replaces the Sunday; a saint's feast is not celebrated. Dates follow the calendar of Brazil (Epiphany on the Sunday
between 2 and 8 January).
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

D = dt.timedelta

# Lower wins. Gaps leave room for the season's own days.
TRIDUUM = 0          # Triduum, Easter, Ash Wednesday, Holy Week, Easter octave
SOLEMNITY = 1
SUNDAY_HIGH = 2      # Sundays of Advent, Lent and Easter
FEAST = 3
SUNDAY = 4           # Sundays of Christmas Time and Ordinary Time
PRIVILEGED = 5       # 17-24 Dec, Christmas octave, Lent weekdays
MEMORIAL = 6
OPTIONAL = 7
FERIA = 8
DEVOTION = 9         # untagged entries ("Dia de S. Bárbara"): never printed

TAGS = {"S": (SOLEMNITY, "solemnity"), "F": (FEAST, "feast"),
        "M": (MEMORIAL, "memorial"), "m": (OPTIONAL, "optional memorial")}
TAG_RE = re.compile(r"\[(S|F|M|m|prec\.)\]\s*")
OMITTED_RE = re.compile(r"\(omitida\)", re.IGNORECASE)
# Feasts of the Lord, which replace a Sunday of Ordinary or Christmas Time (Transfiguration,
# Presentation, Holy Cross, Lateran Basilica, Holy Family, Baptism)
LORD_RE = re.compile(r"Senhor|Cristo|Jesus|Santa Cruz|Latrão|Sagrada Família", re.IGNORECASE)

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_ORD = ["", "First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth",
        "Tenth", "Eleventh", "Twelfth", "Thirteenth", "Fourteenth", "Fifteenth", "Sixteenth",
        "Seventeenth", "Eighteenth", "Nineteenth"]
_TENS = {20: "Twent", 30: "Thirt"}


def ordinal(n: int) -> str:
    if n < 20:
        return _ORD[n]
    tens, unit = divmod(n, 10)
    base = _TENS[tens * 10]
    return f"{base}ieth" if unit == 0 else f"{base}y-{_ORD[unit]}"


@dataclass(frozen=True)
class Day:
    name: str
    rank: int
    label: str | None = None     # rank shown after the name, e.g. "optional memorial"
    from_calendar: bool = False

    def text(self) -> str:
        return f"{self.name} ({self.label})" if self.label else self.name


# --- the Roman calendar -----------------------------------------------------

def easter(year: int) -> dt.date:
    """Gregorian Easter (anonymous algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return dt.date(year, month, day + 1)


def _sunday_on_or_before(d: dt.date) -> dt.date:
    return d - D(days=(d.weekday() + 1) % 7)


def first_advent_sunday(year: int) -> dt.date:
    return _sunday_on_or_before(dt.date(year, 12, 24)) - D(weeks=3)


def epiphany(year: int) -> dt.date:
    """Brazil: the Sunday between 2 and 8 January."""
    jan2 = dt.date(year, 1, 2)
    return jan2 + D(days=(6 - jan2.weekday()) % 7)


def baptism_of_the_lord(year: int) -> dt.date:
    ep = epiphany(year)
    return ep + D(days=1) if ep.day >= 7 else ep + D(weeks=1)


def season_day(d: dt.date) -> Day:
    """The day of the liturgical year with no saint: Sunday, feria or a movable celebration."""
    y = d.year
    wd = WEEKDAYS[d.weekday()]
    sunday = d.weekday() == 6
    ea = easter(y)
    ash = ea - D(days=46)
    pentecost = ea + D(days=49)
    adv1 = first_advent_sunday(y)
    christ_king = adv1 - D(weeks=1)
    christmas = dt.date(y, 12, 25)

    # Christmas Time, from 25 December to the Baptism of the Lord
    if d == christmas:
        return Day("The Nativity of the Lord", SOLEMNITY)
    if d > christmas:
        holy_family = next((dt.date(y, 12, n) for n in range(26, 32) if dt.date(y, 12, n).weekday() == 6),
                           dt.date(y, 12, 30))
        if d == holy_family:
            return Day("The Holy Family of Jesus, Mary and Joseph", FEAST)
        return Day(f"{ordinal(d.day - 24)} Day within the Octave of Christmas", PRIVILEGED)
    if d == dt.date(y, 1, 1):
        return Day("Mary, the Holy Mother of God", SOLEMNITY)
    baptism = baptism_of_the_lord(y)
    if d < baptism:
        if d == epiphany(y):
            return Day("The Epiphany of the Lord", SOLEMNITY)
        if sunday:
            return Day("Second Sunday after the Nativity", SUNDAY)
        return Day(f"{wd} of Christmas Time", FERIA)
    if d == baptism:
        return Day("The Baptism of the Lord", FEAST)

    # Advent
    if d >= adv1:
        week = (d - adv1).days // 7 + 1
        if sunday:
            return Day(f"{ordinal(week)} Sunday of Advent", SUNDAY_HIGH)
        if d.day >= 17:
            return Day(f"{wd} of Advent, {d.day} December", PRIVILEGED)
        return Day(f"{wd} of the {ordinal(week)} Week of Advent", FERIA)

    # Lent and the Paschal Triduum
    if d == ash:
        return Day("Ash Wednesday", TRIDUUM)
    if ash < d < ea:
        named = {ea - D(days=7): "Palm Sunday of the Passion of the Lord", ea - D(days=3): "Holy Thursday",
                 ea - D(days=2): "Friday of the Passion of the Lord", ea - D(days=1): "Holy Saturday"}
        if d in named:
            return Day(named[d], TRIDUUM)
        if d > ea - D(days=7):
            return Day(f"{wd} of Holy Week", TRIDUUM)
        if d < ash + D(days=4):
            return Day(f"{wd} after Ash Wednesday", PRIVILEGED)
        week = (d - (ash + D(days=4))).days // 7 + 1
        if sunday:
            return Day(f"{ordinal(week)} Sunday of Lent", SUNDAY_HIGH)
        return Day(f"{wd} of the {ordinal(week)} Week of Lent", PRIVILEGED)

    # Easter Time
    if ea <= d <= pentecost:
        if d == ea:
            return Day("Easter Sunday of the Resurrection of the Lord", TRIDUUM)
        if d < ea + D(days=7):
            return Day(f"{wd} within the Octave of Easter", TRIDUUM)
        if d == pentecost:
            return Day("Pentecost Sunday", SOLEMNITY)
        week = (d - ea).days // 7 + 1
        if sunday:
            return Day(f"{ordinal(week)} Sunday of Easter", SUNDAY_HIGH if week > 2 else TRIDUUM)
        return Day(f"{wd} of the {ordinal(week)} Week of Easter", FERIA)

    # Ordinary Time
    movable = {pentecost + D(weeks=1): "The Most Holy Trinity",
               pentecost + D(days=11): "The Most Holy Body and Blood of Christ",
               pentecost + D(days=19): "The Most Sacred Heart of Jesus",
               christ_king: "Our Lord Jesus Christ, King of the Universe"}
    if d in movable:
        return Day(movable[d], SOLEMNITY)
    if d < ash:
        anchor = epiphany(y) if baptism.weekday() == 0 else baptism
        week = (d - anchor).days // 7 + 1
    else:
        week = 34 - (christ_king - _sunday_on_or_before(d)).days // 7
    if sunday:
        return Day(f"{ordinal(week)} Sunday in Ordinary Time", SUNDAY)
    return Day(f"{wd} of the {ordinal(week)} Week in Ordinary Time", FERIA)


# --- the reader's calendar --------------------------------------------------

def clean_name(title: str) -> str:
    return re.sub(r"\s+", " ", OMITTED_RE.sub("", TAG_RE.sub("", title))).strip()


def calendar_day(ev: dict, d: dt.date) -> Day | None:
    """A liturgical calendar event as a ranked Day; None when it is omitted this year."""
    title = ev["title"]
    if OMITTED_RE.search(title):
        return None
    name = (ev.get("title_en") or "").strip() or clean_name(title)
    tags = [t for t in TAG_RE.findall(title) if t in TAGS]
    if tags:
        rank, label = TAGS[tags[0]]
        return Day(name, rank, label, from_calendar=True)
    if d.weekday() == 6 and re.search(r"domingo", title, re.IGNORECASE):
        return Day(name, -1, from_calendar=True)   # the Sunday itself; takes the computed rank
    return Day(name, DEVOTION, from_calendar=True)


def demote_on_privileged_days(day: Day, season: Day) -> Day:
    """Memorials are not celebrated on privileged weekdays; solemnities and feasts keep their rank."""
    if day.rank in (MEMORIAL, OPTIONAL) and season.rank <= PRIVILEGED:
        return Day(day.name, DEVOTION, "commemoration", day.from_calendar)
    return day


def resolve(events: list[dict], d: dt.date) -> tuple[Day, list[Day]]:
    """The winning celebration of `d` and the other entries of the calendar."""
    season = season_day(d)
    days: list[Day] = []
    for ev in events:
        day = calendar_day(ev, d)
        if day is None:
            continue
        if day.rank == -1:      # the calendar's own Sunday replaces the computed one
            season = Day(day.name, season.rank, from_calendar=True)
            continue
        if day.rank == FEAST and d.weekday() == 6 and season.rank == SUNDAY and not LORD_RE.search(ev["title"]):
            continue            # a saint's feast gives way to the Sunday (it is not celebrated)
        days.append(demote_on_privileged_days(day, season))
    # calendar entries win ties: they are the source
    ranked = sorted(days + [season], key=lambda x: (x.rank, not x.from_calendar))
    winner = ranked[0]
    others = [x for x in ranked[1:] if x.from_calendar]
    return winner, others


@dataclass(frozen=True)
class Masthead:
    day: str                          # first line: the celebration that wins
    commemoration: str | None         # second line: a memorial that gives way on a privileged weekday
    notes: list[str]                  # other observances, printed in the Agenda


def masthead(events: list[dict], d: dt.date) -> Masthead:
    winner, others = resolve(events, d)
    comm = [o for o in others if o.label == "commemoration"]
    rest = [o.text() for o in others if o not in comm[:1]]
    return Masthead(winner.text(), comm[0].name if comm else None, rest)
