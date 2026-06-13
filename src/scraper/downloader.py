from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)


@dataclass
class DownloadStats:
    total: int = 0
    success: int = 0
    skipped: int = 0
    failed: int = 0
    errors: list[tuple[str, str]] = field(default_factory=list)


class ReplayDownloader:
    """Descarga replays desde Pokémon Showdown."""

    BASE_URL = "https://replay.pokemonshowdown.com"

    def __init__(
        self,
        output_dir: str | Path = "data/replays",
        *,
        max_concurrent: int = 5,
        max_retries: int = 3,
        request_delay: float = 0.2,
        timeout: float = 30.0,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.max_concurrent = max_concurrent
        self.max_retries = max_retries
        self.request_delay = request_delay
        self.timeout = timeout

    async def download(self, replay_id: str) -> str | None:
        """Descarga un replay individual por su ID.

        Args:
            replay_id: ID del replay (ej: '2025-vgc-1234567890')

        Returns:
            Ruta al archivo descargado, o None si falla.
        """
        path = self.output_dir / f"{replay_id}.log"
        if path.exists():
            logger.debug("Ya descargado: %s", replay_id)
            return str(path)

        url = f"{self.BASE_URL}/{replay_id}.log"

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.get(url)

                if resp.is_error:
                    if resp.status_code == 404:
                        logger.warning("No encontrado (404): %s", replay_id)
                        return None
                    logger.warning(
                        "Error HTTP %s en %s (intento %d/%d)",
                        resp.status_code,
                        replay_id,
                        attempt + 1,
                        self.max_retries,
                    )
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(2**attempt)
                    continue

                path.write_text(resp.text, encoding="utf-8")
                logger.info("Descargado: %s", replay_id)
                return str(path)

            except (httpx.RequestError, httpx.TimeoutException) as e:
                logger.warning(
                    "Error de conexión en %s (intento %d/%d): %s",
                    replay_id,
                    attempt + 1,
                    self.max_retries,
                    e,
                )

            if attempt < self.max_retries - 1:
                await asyncio.sleep(2**attempt)

        logger.error("Falló definitivamente: %s", replay_id)
        return None

    async def download_many(
        self, replay_ids: list[str], *, stats: DownloadStats | None = None
    ) -> list[str]:
        """Descarga múltiples replays en concurrente.

        Args:
            replay_ids: Lista de IDs de replays.
            stats: Objeto opcional para recolectar estadísticas.

        Returns:
            Lista de rutas a los archivos descargados exitosamente.
        """
        if stats is None:
            stats = DownloadStats()
        stats.total += len(replay_ids)

        sem = asyncio.Semaphore(self.max_concurrent)

        async def bounded_download(rid: str) -> str | None:
            async with sem:
                result = await self.download(rid)
                await asyncio.sleep(self.request_delay)
                return result

        tasks = [bounded_download(rid) for rid in replay_ids]
        results = await asyncio.gather(*tasks)

        paths: list[str] = []
        for rid, result in zip(replay_ids, results, strict=False):
            if result is None:
                stats.failed += 1
                stats.errors.append((rid, "download_failed"))
            else:
                stats.success += 1
                paths.append(result)

        logger.info(
            "Batch completo: %d ok, %d fallos de %d",
            stats.success,
            stats.failed,
            stats.total,
        )
        return paths

    async def search_replays(
        self,
        format: str = "gen9vgc2025recent",
        *,
        limit: int = 50,
        page: int = 1,
    ) -> list[str]:
        """Busca replays por formato en Pokémon Showdown.

        Args:
            format: Formato a buscar (ej: 'gen9vgc2025recent').
            limit: Número máximo de resultados por página.
            page: Número de página.

        Returns:
            Lista de IDs de replays.
        """
        url = f"{self.BASE_URL}/search.json"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                url,
                params={"format": format, "num": limit, "page": page},
            )
            if resp.is_error:
                logger.warning("Error en búsqueda: HTTP %s", resp.status_code)
                return []
            data = resp.json()

        if not isinstance(data, list):
            logger.warning("Respuesta de búsqueda inesperada: %s", type(data))
            return []

        return [entry["id"] for entry in data if isinstance(entry, dict) and "id" in entry]

    async def search_and_download(
        self,
        format: str = "gen9vgc2025recent",
        *,
        limit: int = 50,
        pages: int = 1,
    ) -> list[str]:
        """Busca y descarga replays en un solo paso.

        Args:
            format: Formato a buscar.
            limit: Resultados por página.
            pages: Número de páginas a recorrer.

        Returns:
            Lista de rutas a los archivos descargados.
        """
        all_ids: list[str] = []
        for p in range(1, pages + 1):
            ids = await self.search_replays(format=format, limit=limit, page=p)
            all_ids.extend(ids)

        return await self.download_many(all_ids)
