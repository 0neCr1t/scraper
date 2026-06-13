"""Muestra el resultado del scraper para un replay en consola.

Uso:
    python show_replay.py <replay_id>
    python show_replay.py data/replays/mi_replay.log
"""

import json
import sys
from pathlib import Path

from src.scraper.parser import ReplayParser


def show_replay(source: str) -> None:
    """Parsea y muestra un replay."""
    parser = ReplayParser()

    if source.endswith(".log") and Path(source).exists():
        states = parser.parse_file(source)
    else:
        log_path = Path("data/replays") / f"{source}.log"
        if not log_path.exists():
            print(f"Archivo no encontrado: {log_path}")
            print("Usa 'python -m src.scraper download <id>' primero, o pasa la ruta directa.")
            return
        states = parser.parse_file(log_path)

    if not states:
        print("No se encontraron estados en el replay.")
        return

    for s in states:
        print(f"========== TURNO {s.turn} ==========")
        print(f"Format:  {s.format}")
        print(f"Weather: {s.field.weather or 'none'}")
        print(f"Terrain: {s.field.terrain or 'none'}")
        print(f"Trick Room: {s.field.trick_room}")
        print(f"Tailwind: ally={s.field.tailwind_ally}, rival={s.field.tailwind_rival}")
        print()

        print("--- ALY (activos) ---")
        for p in s.ally.active:
            print(f"  {p.species:20s} HP {p.hp_current:>3}/{p.hp_max:<3}  status={p.status}  boosts=({p.boosts.atk},{p.boosts.defn},{p.boosts.spa},{p.boosts.spd},{p.boosts.spe})")
            print(f"  {'':20s} item={p.item}  ability={p.ability}")
            print(f"  {'':20s} moves_seen={p.moves_seen}")
            print()

        print("--- RIVAL (activos) ---")
        for p in s.rival.active:
            print(f"  {p.species:20s} HP {p.hp_current:>3}/{p.hp_max:<3}  status={p.status}  boosts=({p.boosts.atk},{p.boosts.defn},{p.boosts.spa},{p.boosts.spd},{p.boosts.spe})")
            print(f"  {'':20s} item={p.item}  ability={p.ability}")
            print(f"  {'':20s} moves_seen={p.moves_seen}")
            print()

        if s.available_moves:
            print("--- MOVIMIENTOS DISPONIBLES ---")
            for i, slot_moves in enumerate(s.available_moves):
                print(f"  Slot {i}:")
                for m in slot_moves:
                    dmg = f"{m.damage_range[0]}-{m.damage_range[1]}" if m.damage_range else "?"
                    ohko = f"OHKO={m.ohko_probability:.0%}" if m.ohko_probability is not None else ""
                    twohko = f"2HKO={m.twohko_probability:.0%}" if m.twohko_probability is not None else ""
                    extra = f"  [{dmg}] {ohko} {twohko}".strip()
                    print(f"    {m.move:20s} -> {m.target:15s}  {extra}")
            print()

        print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    show_replay(sys.argv[1])
