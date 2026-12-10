import datetime as dt

import pytest

from nuntius import liturgy


def ev(title, en=None):
    return {"title": title, "title_en": en}


def line(day, *events):
    m = liturgy.masthead(list(events), dt.date.fromisoformat(day))
    return m.day, m.notes


def test_easter_dates():
    assert liturgy.easter(2026) == dt.date(2026, 4, 5)
    assert liturgy.easter(2027) == dt.date(2027, 3, 28)
    assert liturgy.first_advent_sunday(2026) == dt.date(2026, 11, 29)


@pytest.mark.parametrize("day,name", [
    ("2026-12-10", "Thursday of the Second Week of Advent"),
    ("2026-12-13", "Third Sunday of Advent"),
    ("2026-12-21", "Monday of Advent, 21 December"),
    ("2026-12-29", "Fifth Day within the Octave of Christmas"),
    ("2026-12-27", "The Holy Family of Jesus, Mary and Joseph"),
    ("2026-01-05", "Monday of Christmas Time"),
    ("2026-01-04", "The Epiphany of the Lord"),
    ("2026-01-12", "Monday of the First Week in Ordinary Time"),
    ("2026-01-18", "Second Sunday in Ordinary Time"),
    ("2026-02-18", "Ash Wednesday"),
    ("2026-02-19", "Thursday after Ash Wednesday"),
    ("2026-02-22", "First Sunday of Lent"),
    ("2026-03-30", "Monday of Holy Week"),
    ("2026-04-02", "Holy Thursday"),
    ("2026-04-07", "Tuesday within the Octave of Easter"),
    ("2026-04-12", "Second Sunday of Easter"),
    ("2026-05-24", "Pentecost Sunday"),
    ("2026-05-25", "Monday of the Eighth Week in Ordinary Time"),
    ("2026-11-22", "Our Lord Jesus Christ, King of the Universe"),
    ("2026-11-16", "Monday of the Thirty-Third Week in Ordinary Time"),
])
def test_season_day(day, name):
    assert liturgy.season_day(dt.date.fromisoformat(day)).name == name


def test_ordinal_words():
    assert liturgy.ordinal(21) == "Twenty-First"
    assert liturgy.ordinal(30) == "Thirtieth"
    assert liturgy.ordinal(34) == "Thirty-Fourth"


def test_optional_memorial_beats_the_weekday():
    # 10 Dec 2026: the edition that printed the Advent weekday instead of Loreto
    assert line("2026-12-10", ev("[m] Nossa Senhora de Loreto", "Our Lady of Loreto")) == \
        ("Our Lady of Loreto (optional memorial)", [])


def test_ranks_in_order():
    assert line("2026-12-08", ev("[S] [prec.] Imaculada Conceição da Virgem Maria",
                                 "The Immaculate Conception of the Blessed Virgin Mary"),
                ev("Novena à Imaculada"))[0] == \
        "The Immaculate Conception of the Blessed Virgin Mary (solemnity)"
    assert line("2026-12-12", ev("[F] Nossa Senhora de Guadalupe", "Our Lady of Guadalupe"))[0] == \
        "Our Lady of Guadalupe (feast)"
    assert line("2026-12-03", ev("[M] S. Francisco Xavier", "Saint Francis Xavier"))[0] == \
        "Saint Francis Xavier (memorial)"


def test_memorial_wins_over_optional_and_devotion_goes_to_notes():
    day, notes = line("2026-12-04", ev("Dia de S. Bárbara", "Saint Barbara's Day"),
                      ev("[m] S. João Damasceno", "Saint John Damascene"))
    assert day == "Saint John Damascene (optional memorial)"
    assert notes == ["Saint Barbara's Day"]


def test_omitted_and_sunday():
    day, notes = line("2026-12-13", ev("Terceiro Domingo do Advento", "Third Sunday of Advent (Gaudete)"),
                      ev("[M] S. Luzia (omitida)", "Saint Lucy"))
    assert day == "Third Sunday of Advent (Gaudete)"      # the calendar's own Sunday name wins
    assert notes == []


def test_sunday_against_feasts():
    # a feast on an Advent Sunday gives way
    assert line("2026-12-13", ev("[F] Festa X", "Feast X"))[0] == "Third Sunday of Advent"
    # a feast of the Lord replaces a Sunday in Ordinary Time (Transfiguration, Sunday 6 Aug 2028)
    assert line("2028-08-06", ev("[F] Transfiguração do Senhor", "The Transfiguration of the Lord"))[0] == \
        "The Transfiguration of the Lord (feast)"
    # a saint's feast does not (St Bartholomew, Sunday 24 Aug 2025)
    assert line("2025-08-24", ev("[F] S. Bartolomeu", "Saint Bartholomew")) == \
        ("Twenty-First Sunday in Ordinary Time", [])


def test_privileged_weekdays_show_the_commemoration_on_a_second_line():
    m = liturgy.masthead([ev("[m] S. Pedro Canísio", "Saint Peter Canisius")], dt.date(2026, 12, 21))
    assert (m.day, m.commemoration, m.notes) == ("Monday of Advent, 21 December", "Saint Peter Canisius", [])
    m = liturgy.masthead([ev("[m] S. Tomás Becket", "Saint Thomas Becket")], dt.date(2026, 12, 29))
    assert (m.day, m.commemoration) == ("Fifth Day within the Octave of Christmas", "Saint Thomas Becket")
    m = liturgy.masthead([ev("[m] S. Patrício", "Saint Patrick")], dt.date(2026, 3, 17))
    assert (m.day, m.commemoration) == ("Tuesday of the Fourth Week of Lent", "Saint Patrick")
    # an ordinary weekday has no second line
    assert liturgy.masthead([ev("[m] Nossa Senhora de Loreto", "Our Lady of Loreto")],
                            dt.date(2026, 12, 10)).commemoration is None


def test_portuguese_title_without_tags_when_no_translation():
    assert line("2026-12-11", ev("[m] S. Dâmaso I"))[0] == "S. Dâmaso I (optional memorial)"
