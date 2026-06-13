from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.scraper.pipeline import Pipeline, PipelineStats


@pytest.fixture
def pipeline(tmp_path: Path) -> Pipeline:
    return Pipeline(output_dir=str(tmp_path))


@pytest.mark.asyncio
async def test_pipeline_init(tmp_path: Path):
    pipe = Pipeline(output_dir=str(tmp_path))
    assert pipe.downloader is not None
    assert pipe.parser is not None
    assert pipe.enricher is not None
    assert pipe.storage is not None


@pytest.mark.asyncio
async def test_process_replay_download_fails(pipeline: Pipeline):
    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=httpx.Response(404))):
        samples = await pipeline.process_replay("nonexistent")

    assert samples == []


@pytest.mark.asyncio
async def test_process_replay_already_processed(pipeline: Pipeline):
    pipeline.storage.mark_processed("already-done")

    with patch("httpx.AsyncClient.get") as mock_get:
        samples = await pipeline.process_replay("already-done")

    assert samples == []
    mock_get.assert_not_called()


@pytest.mark.asyncio
async def test_process_replay_force_reprocess(pipeline: Pipeline):
    pipeline.storage.mark_processed("reprocess-me")
    resp = httpx.Response(200, text="|tier|vgc2025\n|turn|1\n|win|Alice\n")

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        samples = await pipeline.process_replay("reprocess-me", force=True)

    assert len(samples) > 0


@pytest.mark.asyncio
async def test_process_replay_full_flow(pipeline: Pipeline):
    log = """\
|tier|vgc2025
|player|p1|Alice|1200
|player|p2|Bob|1150
|teamsize|p1|2
|teamsize|p2|2
|poke|p1|Tornadus|Focus Sash|Prankster
|poke|p1|Incineroar|Sitrus Berry|Intimidate
|poke|p2|Garchomp|Life Orb|Rough Skin
|poke|p2|Flutter Mane|Booster Energy|Protosynthesis
|start
|switch|p1a|Tornadus, Focus Sash|287/287
|switch|p1b|Incineroar, Sitrus Berry|331/331
|switch|p2a|Garchomp, Life Orb|331/331
|switch|p2b|Flutter Mane, Booster Energy|301/301
|turn|1
|move|p1a|Bleakwind Storm|p2a
|-damage|p2a|249/331
|move|p2a|Earthquake|p1a|p1b
|-damage|p1a|218/287
|-damage|p1b|217/331
|upkeep
|turn|2
|win|Alice
"""
    resp = httpx.Response(200, text=log)

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        samples = await pipeline.process_replay("full-test")

    assert len(samples) == 3
    assert samples[0].replay_id == "full-test"
    assert samples[0].turn_number == 0
    assert pipeline.storage.is_processed("full-test")


@pytest.mark.asyncio
async def test_pipeline_stats_tracking(pipeline: Pipeline):
    resp = httpx.Response(200, text="|tier|vgc2025\n|turn|1\n|win|Alice\n")
    stats = PipelineStats()

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        await pipeline.process_replay("stats-test-1", stats=stats)
        await pipeline.process_replay("stats-test-2", stats=stats)

    assert stats.replays_found == 2
    assert stats.replays_processed == 2
    assert stats.samples_saved >= 2


@pytest.mark.asyncio
async def test_process_ids(pipeline: Pipeline):
    log = "|tier|vgc2025\n|turn|1\n|win|Alice\n"
    resp = httpx.Response(200, text=log)

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        stats = await pipeline.process_ids(["multi-1", "multi-2"])

    assert stats.replays_found == 2
    assert stats.replays_processed == 2


@pytest.mark.asyncio
async def test_summary(pipeline: Pipeline):
    log = "|tier|vgc2025\n|turn|1\n|win|Alice\n"
    resp = httpx.Response(200, text=log)

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        await pipeline.process_replay("summary-test")

    summary = pipeline.summary()
    assert summary["total_samples"] > 0
    assert summary["total_replays"] >= 1


@pytest.mark.asyncio
async def test_batch_empty_format(pipeline: Pipeline):
    resp = httpx.Response(200, json=[])

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        stats = await pipeline.process_batch(format="nonexistent", limit=5)

    assert stats.replays_found == 0
    assert stats.replays_processed == 0
