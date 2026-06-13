from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

from src.models.state import TrainingSample
from src.scraper.downloader import ReplayDownloader
from src.scraper.enricher import StateEnricher
from src.scraper.parser import ReplayParser
from src.scraper.storage import DatasetStorage

logger = logging.getLogger(__name__)


@dataclass
class PipelineStats:
    replays_found: int = 0
    replays_processed: int = 0
    replays_skipped: int = 0
    replays_failed: int = 0
    turns_total: int = 0
    samples_saved: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)


class Pipeline:
    """Orquesta el flujo completo: download → parse → enrich → store."""

    def __init__(
        self,
        *,
        output_dir: str | Path = "data",
        calc_binary: str | Path | None = None,
        max_concurrent: int = 5,
        request_delay: float = 0.2,
    ) -> None:
        replay_dir = Path(output_dir) / "replays"
        dataset_dir = Path(output_dir) / "dataset"

        self.downloader = ReplayDownloader(
            output_dir=replay_dir,
            max_concurrent=max_concurrent,
            request_delay=request_delay,
        )
        self.parser = ReplayParser()
        self.enricher = StateEnricher(calc_binary=calc_binary)
        self.storage = DatasetStorage(output_dir=dataset_dir)

    async def process_replay(
        self,
        replay_id: str,
        *,
        force: bool = False,
        stats: PipelineStats | None = None,
    ) -> list[TrainingSample]:
        """Procesa un replay completo.

        Args:
            replay_id: ID del replay en Pokémon Showdown.
            force: Si True, reprocesa aunque ya esté marcado como procesado.
            stats: PipelineStats opcional para recolectar estadísticas.

        Returns:
            Lista de TrainingSample generados.
        """
        if stats is None:
            stats = PipelineStats()
        stats.replays_found += 1

        if not force and self.storage.is_processed(replay_id):
            logger.info("Replay ya procesado, saltando: %s", replay_id)
            stats.replays_skipped += 1
            return []

        log_path = await self.downloader.download(replay_id)
        if log_path is None:
            logger.error("No se pudo descargar: %s", replay_id)
            stats.replays_failed += 1
            stats.errors.append((replay_id, "download_failed"))
            return []

        states = self.parser.parse_file(log_path)
        if not states:
            logger.warning("Sin estados parseados: %s", replay_id)
            stats.replays_failed += 1
            stats.errors.append((replay_id, "parse_empty"))
            return []

        samples: list[TrainingSample] = []
        for state in states:
            enriched = await self.enricher.enrich(state)
            sample = TrainingSample(
                state=enriched,
                replay_id=replay_id,
                turn_number=state.turn,
            )
            samples.append(sample)

        self.storage.save_batch(samples)
        self.storage.mark_processed(replay_id)

        stats.replays_processed += 1
        stats.turns_total += len(states)
        stats.samples_saved += len(samples)
        logger.info(
            "Procesado: %s (%d turns, %d samples)",
            replay_id, len(states), len(samples),
        )
        return samples

    async def process_batch(
        self,
        format: str = "gen9vgc2025recent",
        *,
        limit: int = 10,
        pages: int = 1,
        force: bool = False,
    ) -> PipelineStats:
        """Busca y procesa múltiples replays.

        Args:
            format: Formato a buscar.
            limit: Resultados por página.
            pages: Número de páginas.
            force: Reprocesar aunque ya estén en processed.txt.

        Returns:
            PipelineStats con las estadísticas de la ejecución.
        """
        stats = PipelineStats()

        replay_ids = await self.downloader.search_replays(
            format=format, limit=limit, page=1,
        )
        for p in range(2, pages + 1):
            more = await self.downloader.search_replays(
                format=format, limit=limit, page=p,
            )
            replay_ids.extend(more)

        logger.info("Encontrados %d replays de formato %s", len(replay_ids), format)

        sem = asyncio.Semaphore(self.downloader.max_concurrent)

        async def process_one(rid: str) -> None:
            async with sem:
                await self.process_replay(rid, force=force, stats=stats)

        tasks = [process_one(rid) for rid in replay_ids]
        await asyncio.gather(*tasks)

        logger.info(
            "Batch completo: %d procesados, %d saltados, %d fallos de %d",
            stats.replays_processed,
            stats.replays_skipped,
            stats.replays_failed,
            stats.replays_found,
        )
        return stats

    async def process_ids(
        self,
        replay_ids: list[str],
        *,
        force: bool = False,
    ) -> PipelineStats:
        """Procesa una lista específica de IDs de replay."""
        stats = PipelineStats()

        sem = asyncio.Semaphore(self.downloader.max_concurrent)

        async def process_one(rid: str) -> None:
            async with sem:
                await self.process_replay(rid, force=force, stats=stats)

        tasks = [process_one(rid) for rid in replay_ids]
        await asyncio.gather(*tasks)
        return stats

    def summary(self) -> dict:
        """Resumen del estado actual del dataset."""
        ds_stats = self.storage.summary()
        return {
            "total_samples": ds_stats.total_samples,
            "total_replays": ds_stats.total_replays,
            "formats": ds_stats.formats,
            "results": ds_stats.results,
        }
