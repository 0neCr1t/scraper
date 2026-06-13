from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.models.battle import Boosts, EVs, FullPokemon, PartialPokemon
from src.models.state import AvailableMove, GameState, RivalSide, Side
from src.scraper.enricher import StateEnricher


def _mock_proc(
    returncode: int = 0, stdout: str = "{}", stderr: str = ""
) -> MagicMock:
    proc = MagicMock()
    proc.returncode = returncode
    proc.communicate = AsyncMock(return_value=(stdout.encode(), stderr.encode()))
    proc.stdin = MagicMock()
    proc.stdout = MagicMock()
    proc.stderr = MagicMock()
    return proc


@pytest.mark.asyncio
async def test_enricher_no_binary():
    enricher = StateEnricher()
    state = GameState()
    result = await enricher.enrich(state)
    assert result is state


@pytest.mark.asyncio
async def test_enricher_nonexistent_binary():
    enricher = StateEnricher(calc_binary="/nonexistent/calc")
    state = GameState()
    result = await enricher.enrich(state)
    assert result is state


@pytest.mark.asyncio
async def test_enricher_empty_available_moves_no_generation(tmp_path):
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")
    enricher = StateEnricher(calc_binary=str(bin_path))
    state = GameState(ally=Side(active=[FullPokemon(
        species="Tornadus", hp_current=287, hp_max=287,
        item="Focus Sash", ability="Prankster",
        moves=["Bleakwind Storm", "Tailwind", "Protect", "Taunt"],
        nature="Timid", evs=EVs(hp=4, spa=252, spe=252),
        boosts=Boosts(),
    )]))
    result = await enricher.enrich(state)
    assert len(result.available_moves) == 1


@pytest.mark.asyncio
async def test_enricher_generates_available_moves(tmp_path):
    calc_result = {
        "damage_range": [132, 156],
        "ohko_probability": 0.0,
        "twohko_probability": 0.87,
    }
    proc = _mock_proc(stdout=json.dumps(calc_result))
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=proc)):
        enricher = StateEnricher(calc_binary=str(bin_path))
        state = GameState(
            ally=Side(active=[FullPokemon(
                species="Tornadus", hp_current=287, hp_max=287,
                item="Focus Sash", ability="Prankster",
                moves=["Bleakwind Storm"],
                nature="Timid", evs=EVs(hp=4, spa=252, spe=252),
                boosts=Boosts(),
            )]),
            rival=RivalSide(active=[PartialPokemon(
                species="Garchomp",
                hp_percent=100.0,
            )]),
        )
        result = await enricher.enrich(state)

    assert len(result.available_moves) == 1
    am = result.available_moves[0][0]
    assert am.move == "Bleakwind Storm"
    assert am.damage_range == [132, 156]
    assert am.ohko_probability == 0.0
    assert am.twohko_probability == 0.87


@pytest.mark.asyncio
async def test_enricher_batch_mode(tmp_path):
    results = [
        {"damage_range": [100, 120], "ohko_probability": 0.0, "twohko_probability": 0.5},
        {"damage_range": [80, 96], "ohko_probability": 0.0, "twohko_probability": 0.3},
    ]
    proc = _mock_proc(stdout=json.dumps(results))
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=proc)):
        enricher = StateEnricher(calc_binary=str(bin_path), batch=True)
        state = GameState(
            available_moves=[
                [AvailableMove(move="FakeMove1", target="rival_left")],
                [AvailableMove(move="FakeMove2", target="rival_left")],
            ],
            ally=Side(active=[
                FullPokemon(
                    species="P1", hp_current=100, hp_max=100,
                    item="", ability="", moves=["FakeMove1"],
                    nature="Serious", evs=EVs(),
                ),
                FullPokemon(
                    species="P2", hp_current=100, hp_max=100,
                    item="", ability="", moves=["FakeMove2"],
                    nature="Serious", evs=EVs(),
                ),
            ]),
            rival=RivalSide(active=[
                PartialPokemon(species="D1"),
                PartialPokemon(species="D2"),
            ]),
        )
        result = await enricher.enrich(state)

    assert result.available_moves[0][0].damage_range == [100, 120]
    assert result.available_moves[1][0].damage_range == [80, 96]


@pytest.mark.asyncio
async def test_enricher_calc_error_returns_none(tmp_path):
    proc = _mock_proc(returncode=1, stdout="", stderr="error msg")
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")

    with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=proc)):
        enricher = StateEnricher(calc_binary=str(bin_path))
        state = GameState(
            available_moves=[[AvailableMove(move="Test", target="rival_left")]],
            ally=Side(active=[FullPokemon(
                species="T", hp_current=100, hp_max=100,
                item="", ability="", moves=["Test"],
                nature="Serious", evs=EVs(),
            )]),
            rival=RivalSide(active=[PartialPokemon(species="D")]),
        )
        result = await enricher.enrich(state)

    assert result.available_moves[0][0].damage_range is None


@pytest.mark.asyncio
async def test_enricher_no_rivals(tmp_path):
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")
    enricher = StateEnricher(calc_binary=str(bin_path))
    state = GameState(
        available_moves=[[AvailableMove(move="Test", target="rival_left")]],
        ally=Side(active=[FullPokemon(
            species="T", hp_current=100, hp_max=100,
            item="", ability="", moves=["Test"],
            nature="Serious", evs=EVs(),
        )]),
    )
    result = await enricher.enrich(state)
    assert result is state


@pytest.mark.asyncio
async def test_enricher_no_active_ally(tmp_path):
    bin_path = tmp_path / "calc.exe"
    bin_path.write_text("")
    enricher = StateEnricher(calc_binary=str(bin_path))
    state = GameState(rival=RivalSide(active=[PartialPokemon(species="D")]))
    result = await enricher.enrich(state)
    assert result is state
    assert result.available_moves == []


@pytest.mark.asyncio
async def test_enricher_target_mapping():
    left = _pick_defender("rival_left", GameState(
        rival=RivalSide(active=[
            PartialPokemon(species="Left"),
            PartialPokemon(species="Right"),
        ])
    ))
    assert left is not None
    assert left.species == "Left"

    right = _pick_defender("rival_right", GameState(
        rival=RivalSide(active=[
            PartialPokemon(species="Left"),
            PartialPokemon(species="Right"),
        ])
    ))
    assert right is not None
    assert right.species == "Right"


def _pick_defender(target: str, state: GameState):
    from src.scraper.enricher import StateEnricher
    return StateEnricher._pick_defender(target, state)
