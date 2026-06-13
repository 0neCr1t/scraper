from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from src.models.battle import EVs, FullPokemon, PartialPokemon
from src.models.state import AvailableMove, GameState

logger = logging.getLogger(__name__)

_TARGET_MAP = {
    ("a", 0): "rival_left",
    ("a", 1): "rival_right",
    ("b", 0): "rival_right",
    ("b", 1): "rival_left",
}


def _build_calc_request(
    attacker: FullPokemon | PartialPokemon,
    defender: FullPokemon | PartialPokemon,
    move_name: str,
    state: GameState,
) -> dict:
    return {
        "attacker": {
            "species": attacker.species,
            "level": getattr(attacker, "level", 100),
            "ability": attacker.ability or "Unknown",
            "item": attacker.item or "",
            "nature": attacker.nature or "Serious",
            "evs": _evs_dict(attacker.evs),
            "status": attacker.status,
            "boosts": attacker.boosts.model_dump(),
        },
        "defender": {
            "species": defender.species,
            "level": 100,
            "ability": defender.ability or "Unknown",
            "item": defender.item or "",
            "nature": defender.nature or "Serious",
            "evs": _evs_dict(defender.evs),
            "status": defender.status,
            "boosts": defender.boosts.model_dump(),
        },
        "move": move_name,
        "field": {
            "weather": state.field.weather,
            "terrain": state.field.terrain,
            "trick_room": state.field.trick_room,
        },
    }


def _evs_dict(evs: EVs | None) -> dict[str, int]:
    if evs is None:
        return {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}
    return evs.model_dump()


def _guess_target(slot_index: int, defender_index: int) -> str:
    return _TARGET_MAP.get((chr(97 + slot_index), defender_index), "rival_left")


def _default_targets(slot_count: int) -> list[str]:
    if slot_count == 1:
        return ["rival_left"]
    return ["rival_left", "rival_right"]


class StateEnricher:
    """Enriquece estados de batalla con cálculos de daño.

    Invoca el binario calc (0necrit-calc) como subproceso para obtener
    rangos de daño, probabilidades de OHKO/2HKO, etc.
    """

    def __init__(
        self,
        calc_binary: str | Path | None = None,
        *,
        batch: bool = True,
    ) -> None:
        self.calc_binary = Path(calc_binary) if calc_binary else None
        self.batch = batch

    async def enrich(self, state: GameState) -> GameState:
        """Enriquece el estado con datos de daño.

        Si available_moves está vacío, los genera desde los movimientos
        conocidos de los Pokémon activos del ally.

        Args:
            state: Estado de batalla sin enriquecer.

        Returns:
            Estado con available_moves poblados con datos de daño.
        """
        if not self.calc_binary or not self.calc_binary.exists():
            logger.debug("calc binary no disponible, saltando enriquecimiento")
            return state

        if not state.available_moves:
            state.available_moves = self._build_available_moves(state)

        if not state.available_moves:
            return state

        requests = self._build_requests(state)
        if not requests:
            return state

        if self.batch:
            results = await self._call_calc_batch(requests)
            self._apply_results(state, results, requests)
        else:
            results = await asyncio.gather(
                *[self._call_calc_single(r) for r in requests]
            )
            self._apply_results(state, results, requests)

        return state

    @staticmethod
    def _build_available_moves(state: GameState) -> list[list[AvailableMove]]:
        """Genera available_moves desde los Pokémon activos del ally.

        Returns:
            Lista por slot, cada slot con un AvailableMove por movimiento conocido.
        """
        moves_by_slot: list[list[AvailableMove]] = []
        for slot, mon in enumerate(state.ally.active):
            known_moves: list[str] = []
            if isinstance(mon, FullPokemon):
                known_moves = mon.moves
            else:
                known_moves = mon.moves_seen

            if not known_moves:
                continue

            slot_moves: list[AvailableMove] = []
            targets = _default_targets(len(state.rival.active))
            for move_name in known_moves:
                for t in targets:
                    slot_moves.append(
                        AvailableMove(move=move_name, target=t)
                    )
            if slot_moves:
                moves_by_slot.append(slot_moves)

        return moves_by_slot

    def _build_requests(self, state: GameState) -> list[dict]:
        """Construye la lista de requests para la calc."""
        requests: list[dict] = []
        for slot, slot_moves in enumerate(state.available_moves):
            if slot >= len(state.ally.active):
                continue
            attacker = state.ally.active[slot]
            for move_info in slot_moves:
                defender = self._pick_defender(move_info.target, state)
                if defender is None:
                    continue
                requests.append(
                    _build_calc_request(attacker, defender, move_info.move, state)
                )
        return requests

    @staticmethod
    def _pick_defender(
        target: str, state: GameState
    ) -> FullPokemon | PartialPokemon | None:
        rivals = state.rival.active
        if not rivals:
            return None
        match target:
            case "rival_left":
                return rivals[0]
            case "rival_right":
                return rivals[-1] if len(rivals) > 1 else rivals[0]
            case "rival" | "rival_any":
                return rivals[0]
            case _:
                return rivals[0]

    async def _call_calc_single(self, request: dict) -> dict | None:
        """Invoca el binario calc para un solo request."""
        if not self.calc_binary:
            return None
        try:
            proc = await asyncio.create_subprocess_exec(
                str(self.calc_binary),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(json.dumps(request).encode()),
                timeout=10.0,
            )
            if proc.returncode != 0:
                logger.warning("calc error (exit %d): %s", proc.returncode, stderr.decode().strip())
                return None
            return json.loads(stdout.decode())
        except (FileNotFoundError, json.JSONDecodeError, asyncio.TimeoutError) as e:
            logger.warning("calc falló: %s", e)
            return None

    async def _call_calc_batch(self, requests: list[dict]) -> list[dict | None]:
        """Invoca el binario calc con todos los requests en un batch."""
        if not self.calc_binary or not requests:
            return [None] * len(requests)

        try:
            proc = await asyncio.create_subprocess_exec(
                str(self.calc_binary),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            payload = json.dumps(requests if len(requests) > 1 else requests[0])
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(payload.encode()),
                timeout=30.0,
            )
            if proc.returncode != 0:
                msg = stderr.decode().strip()
                logger.warning("calc batch error (exit %d): %s", proc.returncode, msg)
                return [None] * len(requests)

            data = json.loads(stdout.decode())
            if isinstance(data, dict):
                return [data]
            if isinstance(data, list):
                if len(data) != len(requests):
                    logger.warning(
                        "calc devolvió %d resultados, esperaba %d",
                        len(data), len(requests),
                    )
                return list(data) + [None] * (len(requests) - len(data))
            return [None] * len(requests)
        except (FileNotFoundError, json.JSONDecodeError, asyncio.TimeoutError) as e:
            logger.warning("calc batch falló: %s", e)
            return [None] * len(requests)

    @staticmethod
    def _apply_results(
        state: GameState,
        results: list[dict | None],
        requests: list[dict],
    ) -> None:
        """Aplica los resultados de la calc a los available_moves."""
        idx = 0
        for slot, slot_moves in enumerate(state.available_moves):
            if slot >= len(state.ally.active):
                continue
            for move_info in slot_moves:
                if idx >= len(results):
                    break
                result = results[idx]
                if result is not None:
                    move_info.damage_range = result.get("damage_range")
                    move_info.ohko_probability = result.get("ohko_probability")
                    move_info.twohko_probability = result.get("twohko_probability")
                idx += 1
