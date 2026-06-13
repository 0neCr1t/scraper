from __future__ import annotations

import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

from src.models.battle import Boosts, EVs, Field, FullPokemon, PartialPokemon
from src.models.state import GameState, RivalSide, Side


class _PokemonState:
    def __init__(self, species: str, player: str, position: str) -> None:
        self.species = species
        self.player = player
        self.position = position
        self.hp_current: int | None = None
        self.hp_max: int | None = None
        self.hp_percent: float | None = None
        self.status: str | None = None
        self.boosts: dict[str, int] = {}
        self.item: str | None = None
        self.ability: str | None = None
        self.moves_seen: list[str] = []
        self.moves_unknown = 4
        self.nature: str | None = None
        self.evs: EVs | None = None
        self.fainted = False

    @property
    def active(self) -> bool:
        return not self.fainted

    @property
    def pos_id(self) -> str:
        return f"{self.player}{self.position}"


class _SideState:
    def __init__(self, player_id: str) -> None:
        self.player_id = player_id
        self.name = ""
        self.team: list[_PokemonState] = []
        self.active_slots: dict[str, _PokemonState | None] = {"a": None, "b": None}
        self.tailwind = False
        self.team_size = 0

    def get_active(self) -> list[_PokemonState]:
        return [p for p in self.active_slots.values() if p is not None and not p.fainted]

    def find_team_member(self, species: str) -> _PokemonState | None:
        for p in self.team:
            if p.species == species and not p.active:
                return p
        return None


class _BattleState:
    def __init__(self) -> None:
        self.format = ""
        self.turn = 0
        self.weather: str | None = None
        self.terrain: str | None = None
        self.trick_room = False
        self.sides: dict[str, _SideState] = {}
        self.ended = False
        self.winner: str | None = None

    def get_or_create_side(self, player_id: str) -> _SideState:
        if player_id not in self.sides:
            self.sides[player_id] = _SideState(player_id)
        return self.sides[player_id]

    def get_pokemon(self, pos_id: str) -> _PokemonState | None:
        if len(pos_id) < 2:
            return None
        player = pos_id[0:2]
        position = pos_id[2] if len(pos_id) > 2 else "a"
        side = self.sides.get(player)
        if side is None:
            return None
        return side.active_slots.get(position)


_HP_RE = re.compile(r"(\d+)/(\d+)(?:\s+(\w+))?")


class ReplayParser:
    """Parsea logs de batalla de Pokémon Showdown a GameState."""

    def parse_file(self, path: str | Path) -> list[GameState]:
        log = Path(path).read_text(encoding="utf-8")
        return self.parse_log(log)

    def parse_log(self, log: str) -> list[GameState]:
        states: list[GameState] = []
        battle = _BattleState()

        for line in log.strip().split("\n"):
            line = line.strip()
            if not line:
                continue
            if not line.startswith("|"):
                continue

            parts = line.split("|")
            msg_type = parts[1]

            match msg_type:
                case "tier":
                    battle.format = parts[2] if len(parts) > 2 else ""
                case "player":
                    self._handle_player(battle, parts)
                case "teamsize":
                    self._handle_teamsize(battle, parts)
                case "poke":
                    self._handle_poke(battle, parts)
                case "turn":
                    self._handle_turn(battle, parts, states)
                case "switch" | "drag":
                    self._handle_switch(battle, parts)
                case "-damage":
                    self._handle_damage(battle, parts)
                case "-heal":
                    self._handle_heal(battle, parts)
                case "-status":
                    self._handle_status(battle, parts)
                case "-curestatus":
                    self._handle_curestatus(battle, parts)
                case "-boost":
                    self._handle_boost(battle, parts)
                case "-unboost":
                    self._handle_unboost(battle, parts)
                case "move":
                    self._handle_move(battle, parts)
                case "-weather":
                    self._handle_weather(battle, parts)
                case "-fieldstart":
                    self._handle_fieldstart(battle, parts)
                case "-fieldend":
                    self._handle_fieldend(battle, parts)
                case "-sidestart":
                    self._handle_sidestart(battle, parts)
                case "-sideend":
                    self._handle_sideend(battle, parts)
                case "faint":
                    self._handle_faint(battle, parts)
                case "win":
                    state = self._snapshot(battle)
                    state.turn = battle.turn
                    states.append(state)
                    battle.ended = True
                    battle.winner = parts[2] if len(parts) > 2 else None
                case "detailschange":
                    self._handle_detailschange(battle, parts)
                case "-mega" | "-ability" | "-crit" | "-supereffective" | "-resisted" | "-immune":
                    pass
                case "-prepare" | "-singleturn" | "-activate" | "-miss" | "-enditem":
                    pass

        return states

    def _handle_player(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 3:
            return
        pid = parts[2]
        name = parts[3] if len(parts) > 3 else ""
        battle.get_or_create_side(pid).name = name

    def _handle_teamsize(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        pid = parts[2]
        size = int(parts[3])
        battle.get_or_create_side(pid).team_size = size

    def _handle_poke(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        pid = parts[2]
        raw_species = parts[3]
        species = raw_species.split(",")[0].strip()
        item = parts[4] if len(parts) > 4 and parts[4] else None
        ability = parts[5] if len(parts) > 5 and parts[5] else None
        side = battle.get_or_create_side(pid)
        mon = _PokemonState(species, pid, "_")
        mon.item = item
        mon.ability = ability
        side.team.append(mon)

    def _handle_turn(
        self, battle: _BattleState, parts: list[str], states: list[GameState]
    ) -> None:
        state = self._snapshot(battle)
        state.turn = battle.turn
        states.append(state)
        battle.turn = int(parts[2]) if len(parts) > 2 else battle.turn + 1

    def _handle_switch(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        pos_id = parts[2]
        species_item = parts[3]
        hp_str = parts[4] if len(parts) > 4 else ""

        player = pos_id[0:2]
        position = pos_id[2] if len(pos_id) > 2 else "a"
        species = species_item.split(",")[0].strip()

        side = battle.get_or_create_side(player)

        if position in side.active_slots and side.active_slots[position] is not None:
            old = side.active_slots[position]
            if old and not old.fainted:
                old.hp_current = 0
                old.fainted = True

        mon = side.find_team_member(species)
        if mon is None:
            mon = _PokemonState(species, player, position)
            side.team.append(mon)

        mon.position = position
        mon.fainted = False
        side.active_slots[position] = mon
        self._apply_hp(mon, hp_str)

    def _handle_damage(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            self._apply_hp(mon, parts[3])

    def _handle_heal(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            self._apply_hp(mon, parts[3])

    def _handle_status(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            mon.status = parts[3]

    def _handle_curestatus(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            mon.status = None

    def _handle_boost(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 5:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            stat = parts[3]
            amount = int(parts[4])
            mon.boosts[stat] = mon.boosts.get(stat, 0) + amount

    def _handle_unboost(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 5:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            stat = parts[3]
            amount = int(parts[4])
            mon.boosts[stat] = mon.boosts.get(stat, 0) - amount

    def _handle_move(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            move_name = parts[3]
            if move_name not in mon.moves_seen:
                mon.moves_seen.append(move_name)
                if mon.moves_unknown > 0:
                    mon.moves_unknown -= 1

    _WEATHER_MAP = {
        "raindance": "rain",
        "rain": "rain",
        "sun": "sun",
        "sunnyday": "sun",
        "desolateland": "sun",
        "primordialsea": "rain",
        "sandstorm": "sand",
        "hail": "hail",
        "snow": "snow",
        "snowscape": "snow",
    }

    def _handle_weather(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 3:
            return
        raw = parts[2].lower()
        if raw == "none":
            battle.weather = None
        else:
            battle.weather = self._WEATHER_MAP.get(raw, "unknown")
            if battle.weather == "unknown":
                logger.warning("Clima no reconocido: %s, usando 'unknown'", parts[2])

    def _handle_fieldstart(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 3:
            return
        condition = parts[2]
        match condition:
            case c if "Trick Room" in c:
                battle.trick_room = True
            case c if "Electric Terrain" in c:
                battle.terrain = "electric"
            case c if "Grassy Terrain" in c:
                battle.terrain = "grassy"
            case c if "Misty Terrain" in c:
                battle.terrain = "misty"
            case c if "Psychic Terrain" in c:
                battle.terrain = "psychic"

    def _handle_fieldend(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 3:
            return
        condition = parts[2]
        match condition:
            case c if "Trick Room" in c:
                battle.trick_room = False
            case c if "Terrain" in c:
                battle.terrain = None

    @staticmethod
    def _parse_player_id(raw: str) -> str:
        return raw.split(":")[0].strip()

    def _handle_sidestart(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        pid = self._parse_player_id(parts[2])
        condition = parts[3]
        if "Tailwind" in condition:
            side = battle.get_or_create_side(pid)
            side.tailwind = True

    def _handle_sideend(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        pid = self._parse_player_id(parts[2])
        condition = parts[3]
        if "Tailwind" in condition:
            side = battle.get_or_create_side(pid)
            side.tailwind = False

    def _handle_detailschange(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 4:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            raw = parts[3]
            mon.species = raw.split(",")[0].strip()

    def _handle_faint(self, battle: _BattleState, parts: list[str]) -> None:
        if len(parts) < 3:
            return
        mon = battle.get_pokemon(parts[2])
        if mon:
            mon.fainted = True
            mon.hp_current = 0

    @staticmethod
    def _apply_hp(mon: _PokemonState, hp_str: str) -> None:
        if hp_str.startswith("0 fnt"):
            mon.hp_current = 0
            mon.hp_percent = 0.0
            mon.fainted = True
            return
        m = _HP_RE.match(hp_str)
        if m:
            mon.hp_current = int(m.group(1))
            mon.hp_max = int(m.group(2))
            mon.hp_percent = mon.hp_current / mon.hp_max * 100 if mon.hp_max else 0
            if m.group(3):
                mon.status = m.group(3)
        else:
            try:
                mon.hp_percent = float(hp_str)
                if mon.hp_max:
                    mon.hp_current = int(mon.hp_max * mon.hp_percent / 100)
            except ValueError:
                if "/" in hp_str:
                    parts = hp_str.split("/")
                    try:
                        mon.hp_current = int(parts[0])
                        mon.hp_max = int(parts[1].split()[0])
                        mon.hp_percent = mon.hp_current / mon.hp_max * 100
                    except (ValueError, IndexError):
                        pass

    def _snapshot(self, battle: _BattleState) -> GameState:
        p1 = battle.sides.get("p1")
        p2 = battle.sides.get("p2")

        return GameState(
            format=battle.format or "unknown",
            turn=battle.turn,
            field=Field(
                weather=battle.weather,
                terrain=battle.terrain,
                trick_room=battle.trick_room,
                tailwind_ally=bool(p1 and p1.tailwind),
                tailwind_rival=bool(p2 and p2.tailwind),
            ),
            ally=self._snapshot_side(p1) if p1 else Side(),
            rival=self._snapshot_rival(p2) if p2 else RivalSide(),
        )

    @staticmethod
    def _snapshot_side(side: _SideState) -> Side:
        return Side(
            active=[
                FullPokemon(
                    species=p.species,
                    hp_current=p.hp_current or 0,
                    hp_max=p.hp_max or 100,
                    status=p.status,
                    boosts=_dict_to_boosts(p.boosts),
                    item=p.item or "unknown",
                    ability=p.ability or "unknown",
                    moves=p.moves_seen[:],
                    nature=p.nature or "unknown",
                    evs=p.evs or EVs(),
                )
                for p in side.get_active()
            ],
            team=[
                FullPokemon(
                    species=p.species,
                    hp_current=p.hp_current or 0,
                    hp_max=p.hp_max or 100,
                    status=p.status,
                    boosts=_dict_to_boosts(p.boosts),
                    item=p.item or "unknown",
                    ability=p.ability or "unknown",
                    moves=p.moves_seen[:],
                    nature=p.nature or "unknown",
                    evs=p.evs or EVs(),
                )
                for p in side.team
            ],
        )

    @staticmethod
    def _snapshot_rival(side: _SideState) -> RivalSide:
        return RivalSide(
            active=[
                PartialPokemon(
                    species=p.species,
                    hp_percent=p.hp_percent,
                    hp_current=p.hp_current,
                    hp_max=p.hp_max,
                    status=p.status,
                    boosts=_dict_to_boosts(p.boosts),
                    item=p.item or "unknown",
                    ability=p.ability or "unknown",
                    moves_seen=p.moves_seen[:],
                    moves_unknown=p.moves_unknown,
                )
                for p in side.get_active()
            ],
            team_seen=[
                PartialPokemon(
                    species=p.species,
                    hp_current=p.hp_current,
                    hp_max=p.hp_max,
                    hp_percent=p.hp_percent,
                    status=p.status,
                    item=p.item or "unknown",
                    ability=p.ability or "unknown",
                    moves_seen=p.moves_seen[:],
                    moves_unknown=p.moves_unknown,
                )
                for p in side.team
            ],
        )


def _dict_to_boosts(d: dict[str, int]) -> Boosts:
    return Boosts(
        atk=d.get("atk", 0),
        defn=d.get("def", 0),
        spa=d.get("spa", 0),
        spd=d.get("spd", 0),
        spe=d.get("spe", 0),
    )
