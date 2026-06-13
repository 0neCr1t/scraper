from __future__ import annotations

from src.models.state import GameState
from src.scraper.parser import ReplayParser, _dict_to_boosts

_LOG = """\
>Battle started between Alice and Bob!
|tier|vgc2025
|rules|Species Clause: Limit one of each Pokémon
|player|p1|Alice|1200
|player|p2|Bob|1150
|teamsize|p1|4
|teamsize|p2|4
|poke|p1|Tornadus|Focus Sash|Prankster
|poke|p1|Incineroar|Sitrus Berry|Intimidate
|poke|p1|Rillaboom|Miracle Seed|Grassy Surge
|poke|p1|Urshifu|Choice Scarf|Unseen Fist
|poke|p2|Garchomp|Life Orb|Rough Skin
|poke|p2|Flutter Mane|Booster Energy|Protosynthesis
|poke|p2|Amoonguss|Rocky Helmet|Regenerator
|poke|p2|Landorus|Choice Scarf|Intimidate
|start
|-fieldstart|Grassy Terrain
|switch|p1a|Tornadus, Focus Sash|287/287
|switch|p1b|Incineroar, Sitrus Berry|331/331
|switch|p2a|Garchomp, Life Orb|331/331
|switch|p2b|Flutter Mane, Booster Energy|301/301
|turn|1
|move|p1a|Bleakwind Storm|p2a|p2a
|-supereffective|p2a
|-damage|p2a|249/331
|-damage|p2b|229/301
|move|p2a|Earthquake|p1a|p1b
|-damage|p1a|218/287
|-damage|p1b|217/331
|move|p1b|Flare Blitz|p2b
|-damage|p2b|182/301
|-damage|p1b|303/331
|move|p2b|Moonblast|p1a
|-damage|p1a|130/287
|-unboost|p1a|spa|1
|-weather|Rain
|turn|2
|move|p1a|Bleakwind Storm|p2a
|-damage|p2a|0/331
|faint|p2a
|-damage|p2b|119/301
|-resisted|p2b
|move|p2b|Moonblast|p1a
|-damage|p1a|0/287
|faint|p1a
|move|p1b|Knock Off|p2b
|-damage|p2b|50/301
|-enditem|p2b|Booster Energy
|-sidestart|p2|Tailwind
|turn|3
|switch|p2a|Amoonguss, Rocky Helmet|364/364
|switch|p1a|Rillaboom, Miracle Seed|364/364
|-fieldstart|Grassy Terrain
|move|p1a|Grassy Glide|p2a
|-damage|p2a|291/364
|move|p2a|Spore|p1a
|-status|p1a|slp
|move|p2b|Moonblast|p1b
|-damage|p1b|179/331
|-unboost|p1b|spa|1
|move|p1b|Flare Blitz|p2b
|-damage|p2b|0/301
|faint|p2b
|-weather|none
|turn|4
|switch|p2b|Landorus, Choice Scarf|331/331
|move|p1a|Grassy Glide|p2a
|-damage|p2a|0/364
|faint|p2a
|move|p1b|Flare Blitz|p2b
|-damage|p2b|231/331
|-damage|p1b|303/331
|move|p2b|Earthquake|p1a|p1b
|-damage|p1a|146/364
|-damage|p1b|179/331
|faint|p1b
|turn|5
|win|Alice
"""


def test_parser_initialization():
    parser = ReplayParser()
    assert parser is not None


def test_parse_empty_log():
    parser = ReplayParser()
    states = parser.parse_log("")
    assert states == []


def test_parse_sample_log():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)

    assert len(states) == 6
    assert all(isinstance(s, GameState) for s in states)


def test_turn_numbers():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)

    assert states[0].turn == 0
    assert states[1].turn == 1
    assert states[2].turn == 2
    assert states[3].turn == 3
    assert states[4].turn == 4
    assert states[5].turn == 5


def test_initial_state():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s0 = states[0]

    assert s0.format == "vgc2025"
    assert len(s0.ally.active) == 2
    assert len(s0.rival.active) == 2
    assert s0.field.terrain == "grassy"
    assert s0.field.weather is None


def test_turn1_damage():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s1 = states[1]

    tornadus = next(p for p in s1.ally.active if p.species == "Tornadus")
    assert tornadus.hp_current == 130
    assert tornadus.hp_max == 287

    garchomp = next(p for p in s1.rival.active if p.species == "Garchomp")
    assert garchomp.hp_current == 249
    assert garchomp.hp_max == 331

    flutter = next(p for p in s1.rival.active if p.species == "Flutter Mane")
    assert flutter.hp_current == 182


def test_turn1_boosts():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s1 = states[1]

    tornadus = next(p for p in s1.ally.active if p.species == "Tornadus")
    assert tornadus.boosts.spa == -1
    assert tornadus.boosts.atk == 0


def test_turn1_moves_seen():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s1 = states[1]

    garchomp = next(p for p in s1.rival.active if p.species == "Garchomp")
    assert "Earthquake" in garchomp.moves_seen

    flutter = next(p for p in s1.rival.active if p.species == "Flutter Mane")
    assert "Moonblast" in flutter.moves_seen


def test_turn1_field():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s1 = states[1]

    assert s1.field.weather == "rain"


def test_turn2_faints():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s2 = states[2]

    ally_species = [p.species for p in s2.ally.active]
    assert "Tornadus" not in ally_species
    assert "Incineroar" in ally_species

    rival_species = [p.species for p in s2.rival.active]
    assert "Garchomp" not in rival_species
    assert "Flutter Mane" in rival_species


def test_turn2_hp():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s2 = states[2]

    flutter = next(p for p in s2.rival.active if p.species == "Flutter Mane")
    assert flutter.hp_current == 50
    assert flutter.hp_max == 301


def test_turn3_switch():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s3 = states[3]

    ally_species = [p.species for p in s3.ally.active]
    assert "Rillaboom" in ally_species
    assert "Incineroar" in ally_species

    rival_species = [p.species for p in s3.rival.active]
    assert "Amoonguss" in rival_species
    assert len(s3.rival.active) == 1


def test_turn3_status():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s3 = states[3]

    rillaboom = next(p for p in s3.ally.active if p.species == "Rillaboom")
    assert rillaboom.status == "slp"

    incineroar = next(p for p in s3.ally.active if p.species == "Incineroar")
    assert incineroar.hp_current == 179


def test_turn3_terrain_weather():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s3 = states[3]

    assert s3.field.terrain == "grassy"
    assert s3.field.weather is None


def test_turn5_win():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s5 = states[5]

    assert s5.turn == 5


def test_rival_partial_info():
    parser = ReplayParser()
    states = parser.parse_log(_LOG)
    s0 = states[0]

    for mon in s0.rival.active:
        assert mon.nature is None
        assert mon.evs is None


def test_dict_to_boosts():
    result = _dict_to_boosts({"atk": 1, "def": -1, "spa": 2})
    assert result.atk == 1
    assert result.defn == -1
    assert result.spa == 2
    assert result.spe == 0
