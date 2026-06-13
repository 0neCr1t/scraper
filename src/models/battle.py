from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Boosts(BaseModel):
    atk: int = 0
    defn: int = Field(default=0, alias="def")
    spa: int = 0
    spd: int = 0
    spe: int = 0

    model_config = {"populate_by_name": True}


class EVs(BaseModel):
    hp: int = 0
    atk: int = 0
    defn: int = Field(default=0, alias="def")
    spa: int = 0
    spd: int = 0
    spe: int = 0

    model_config = {"populate_by_name": True}


Weather = Literal["sun", "rain", "sand", "hail", "snow", "unknown", None]
Terrain = Literal["electric", "grassy", "misty", "psychic", None]
Status = Literal["brn", "par", "slp", "frz", "psn", "tox", None]


class Field(BaseModel):
    weather: Weather = None
    terrain: Terrain = None
    trick_room: bool = False
    tailwind_ally: bool = False
    tailwind_rival: bool = False


class PartialPokemon(BaseModel):
    species: str
    hp_percent: float | None = None
    hp_current: int | None = None
    hp_max: int | None = None
    status: Status = None
    boosts: Boosts = Boosts()
    item: str | None = None
    ability: str | None = None
    moves_seen: list[str] = []
    moves_unknown: int = 0
    nature: str | None = None
    evs: EVs | None = None


class FullPokemon(PartialPokemon):
    hp_current: int
    hp_max: int
    item: str
    ability: str
    moves: list[str]
    nature: str
    evs: EVs
    shiny: bool = False
    level: int = 100
