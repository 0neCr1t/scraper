from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from src.models.state import TrainingSample


@dataclass
class DatasetStats:
    total_samples: int = 0
    total_replays: int = 0
    formats: dict[str, int] = field(default_factory=dict)
    results: dict[str, int] = field(default_factory=dict)


class DatasetStorage:
    """Almacena y recupera muestras de entrenamiento.

    Soporta dos modos:
    - Individual: un archivo JSON por muestra (raw/)
    - JSONL: todas las muestras en un archivo por línea (dataset.jsonl)
    """

    def __init__(self, output_dir: str | Path = "data/dataset") -> None:
        self.output_dir = Path(output_dir)
        self.raw_dir = self.output_dir / "raw"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(exist_ok=True)

    # ---- Save ----

    def save_sample(self, sample: TrainingSample) -> str:
        """Guarda una muestra como JSON individual.

        Args:
            sample: Muestra de entrenamiento.

        Returns:
            Ruta al archivo guardado.
        """
        path = self._sample_path(sample)
        path.write_text(sample.model_dump_json(indent=2), encoding="utf-8")
        return str(path)

    def save_batch(self, samples: list[TrainingSample]) -> list[str]:
        """Guarda múltiples muestras como archivos individuales."""
        return [self.save_sample(s) for s in samples]

    def save_jsonl(
        self,
        samples: list[TrainingSample],
        split: str = "dataset",
    ) -> str:
        """Guarda muestras en formato JSONL.

        Args:
            samples: Lista de muestras.
            split: Nombre del split ('dataset', 'train', 'val', 'test').

        Returns:
            Ruta al archivo JSONL.
        """
        path = self.output_dir / f"{split}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            for s in samples:
                f.write(s.model_dump_json() + "\n")
        return str(path)

    def append_jsonl(self, sample: TrainingSample, split: str = "dataset") -> None:
        """Appendea una muestra al archivo JSONL."""
        path = self.output_dir / f"{split}.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(sample.model_dump_json() + "\n")

    # ---- Load ----

    def load_sample(self, path: str | Path) -> TrainingSample:
        """Carga una muestra desde un archivo JSON individual."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return TrainingSample.model_validate(data)

    def load_jsonl(
        self, split: str = "dataset", limit: int | None = None
    ) -> list[TrainingSample]:
        """Carga muestras desde un archivo JSONL.

        Args:
            split: Nombre del split.
            limit: Número máximo de muestras a cargar.

        Returns:
            Lista de muestras.
        """
        path = self.output_dir / f"{split}.jsonl"
        if not path.exists():
            return []

        samples: list[TrainingSample] = []
        with path.open(encoding="utf-8") as f:
            for i, line in enumerate(f):
                if limit is not None and i >= limit:
                    break
                line = line.strip()
                if line:
                    samples.append(TrainingSample.model_validate(json.loads(line)))
        return samples

    # ---- Iteration ----

    def iter_raw(self) -> Iterator[TrainingSample]:
        """Itera sobre todas las muestras individuales (lazy)."""
        for path in sorted(self.raw_dir.glob("*.json")):
            yield self.load_sample(path)

    def iter_jsonl(self, split: str = "dataset") -> Iterator[TrainingSample]:
        """Itera sobre un archivo JSONL (lazy)."""
        path = self.output_dir / f"{split}.jsonl"
        if not path.exists():
            return
        with path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    yield TrainingSample.model_validate(json.loads(line))

    # ---- Metadata & Tracking ----

    def mark_processed(self, replay_id: str) -> None:
        """Marca un replay como ya procesado."""
        path = self.output_dir / "processed.txt"
        with path.open("a", encoding="utf-8") as f:
            f.write(replay_id + "\n")

    def is_processed(self, replay_id: str) -> bool:
        """Verifica si un replay ya fue procesado."""
        path = self.output_dir / "processed.txt"
        if not path.exists():
            return False
        return replay_id in self._processed_set()

    def _processed_set(self) -> set[str]:
        path = self.output_dir / "processed.txt"
        if not path.exists():
            return set()
        return set(path.read_text(encoding="utf-8").strip().splitlines())

    def summary(self) -> DatasetStats:
        """Calcula estadísticas del dataset."""
        stats = DatasetStats()
        replay_ids: set[str] = set()

        for sample in self.iter_raw():
            stats.total_samples += 1
            if sample.replay_id:
                replay_ids.add(sample.replay_id)
            fmt = sample.state.format
            stats.formats[fmt] = stats.formats.get(fmt, 0) + 1
            if sample.result:
                stats.results[sample.result] = stats.results.get(sample.result, 0) + 1

        stats.total_replays = len(replay_ids)
        return stats

    def save_metadata(self) -> str:
        """Guarda metadatos del dataset en metadata.json."""
        stats = self.summary()
        path = self.output_dir / "metadata.json"
        path.write_text(
            json.dumps(
                {
                    "total_samples": stats.total_samples,
                    "total_replays": stats.total_replays,
                    "formats": stats.formats,
                    "results": stats.results,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return str(path)

    # ---- Listing ----

    def list_samples(self, replay_id: str | None = None) -> list[Path]:
        """Lista archivos de muestra, opcionalmente filtrados por replay."""
        if replay_id:
            return sorted(self.raw_dir.glob(f"{replay_id}_turn*.json"))
        return sorted(self.raw_dir.glob("*.json"))

    # ---- Split ----

    def split(
        self,
        train_ratio: float = 0.8,
        val_ratio: float = 0.1,
        seed: int = 42,
    ) -> dict[str, str]:
        """Divide el dataset en train/val/test y exporta a JSONL.

        Args:
            train_ratio: Proporción para entrenamiento.
            val_ratio: Proporción para validación.
            seed: Semilla para el shuffle.

        Returns:
            Dict con rutas a los archivos: {'train': ..., 'val': ..., 'test': ...}
        """
        import random

        rng = random.Random(seed)
        samples = list(self.iter_raw())
        rng.shuffle(samples)

        n = len(samples)
        n_train = int(n * train_ratio)
        n_val = int(n * val_ratio)

        train = samples[:n_train]
        val = samples[n_train : n_train + n_val]
        test = samples[n_train + n_val :]

        return {
            "train": self.save_jsonl(train, "train"),
            "val": self.save_jsonl(val, "val"),
            "test": self.save_jsonl(test, "test"),
        }

    # ---- Helpers ----

    def _sample_path(self, sample: TrainingSample) -> Path:
        replay = sample.replay_id or "unknown"
        return self.raw_dir / f"{replay}_turn{sample.turn_number:04d}.json"
