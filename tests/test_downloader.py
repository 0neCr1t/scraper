from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.scraper.downloader import DownloadStats, ReplayDownloader


@pytest.fixture
def downloader(tmp_path: Path) -> ReplayDownloader:
    return ReplayDownloader(output_dir=str(tmp_path / "replays"))


@pytest.mark.asyncio
async def test_downloader_initialization(tmp_path: Path):
    d = ReplayDownloader(output_dir=str(tmp_path / "replays"))
    assert d.output_dir.exists()
    assert d.max_concurrent == 5
    assert d.max_retries == 3


@pytest.mark.asyncio
async def test_download_creates_file(downloader: ReplayDownloader):
    resp = httpx.Response(200, text="|tier|vgc2025\n|player|p1|Alice")

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        path = await downloader.download("test-replay-123")

    assert path is not None
    assert Path(path).read_text(encoding="utf-8") == "|tier|vgc2025\n|player|p1|Alice"


@pytest.mark.asyncio
async def test_download_skips_existing(downloader: ReplayDownloader):
    existing = downloader.output_dir / "test-replay-123.log"
    existing.write_text("existing data", encoding="utf-8")

    with patch("httpx.AsyncClient.get") as mock_get:
        path = await downloader.download("test-replay-123")

    assert path == str(existing)
    assert Path(path).read_text(encoding="utf-8") == "existing data"
    mock_get.assert_not_called()


@pytest.mark.asyncio
async def test_download_404_returns_none(downloader: ReplayDownloader):
    resp = httpx.Response(404)

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        path = await downloader.download("nonexistent-replay")

    assert path is None


@pytest.mark.asyncio
async def test_download_retry_on_server_error(downloader: ReplayDownloader):
    resp_500 = httpx.Response(500)
    resp_200 = httpx.Response(200, text="retry success")

    mock_get = AsyncMock(side_effect=[resp_500, resp_200])

    with patch("httpx.AsyncClient.get", new=mock_get):
        path = await downloader.download("retry-replay")

    assert path is not None
    assert Path(path).read_text(encoding="utf-8") == "retry success"


@pytest.mark.asyncio
async def test_download_retry_on_network_error(downloader: ReplayDownloader):
    resp_200 = httpx.Response(200, text="network retry ok")

    mock_get = AsyncMock(
        side_effect=[
            httpx.RequestError("connection failed"),
            resp_200,
        ]
    )

    with patch("httpx.AsyncClient.get", new=mock_get):
        path = await downloader.download("network-retry")

    assert path is not None
    assert Path(path).read_text(encoding="utf-8") == "network retry ok"


@pytest.mark.asyncio
async def test_download_exhausts_retries(downloader: ReplayDownloader):
    resp = httpx.Response(500)
    mock_get = AsyncMock(return_value=resp)

    with patch("httpx.AsyncClient.get", new=mock_get):
        path = await downloader.download("always-fails")

    assert path is None
    assert mock_get.call_count <= downloader.max_retries


@pytest.mark.asyncio
async def test_download_many_concurrent(downloader: ReplayDownloader):
    resp = httpx.Response(200, text="batch ok")

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        paths = await downloader.download_many(["r1", "r2", "r3"])

    assert len(paths) == 3


@pytest.mark.asyncio
async def test_download_many_with_stats(downloader: ReplayDownloader):
    mock_get = AsyncMock(
        side_effect=[
            httpx.Response(200, text="ok"),
            httpx.Response(404),
            httpx.Response(200, text="ok"),
        ]
    )

    stats = DownloadStats()
    with patch("httpx.AsyncClient.get", new=mock_get):
        paths = await downloader.download_many(["ok1", "missing", "ok2"], stats=stats)

    assert len(paths) == 2
    assert stats.total == 3
    assert stats.success == 2
    assert stats.failed == 1


@pytest.mark.asyncio
async def test_search_replays(downloader: ReplayDownloader):
    resp = httpx.Response(200, json=[{"id": "vgc2025-1"}, {"id": "vgc2025-2"}])

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        ids = await downloader.search_replays(format="gen9vgc2025recent", limit=2)

    assert ids == ["vgc2025-1", "vgc2025-2"]


@pytest.mark.asyncio
async def test_search_replays_empty_response(downloader: ReplayDownloader):
    resp = httpx.Response(200, json=[])

    with patch("httpx.AsyncClient.get", new=AsyncMock(return_value=resp)):
        ids = await downloader.search_replays(format="unknown")

    assert ids == []


@pytest.mark.asyncio
async def test_search_and_download(downloader: ReplayDownloader):
    resp_search = httpx.Response(200, json=[{"id": "sr-1"}, {"id": "sr-2"}])
    resp_dl = httpx.Response(200, text="searched ok")

    mock_get = AsyncMock(side_effect=[resp_search, resp_dl, resp_dl])

    with patch("httpx.AsyncClient.get", new=mock_get):
        paths = await downloader.search_and_download(format="vgc2025", limit=2)

    assert len(paths) == 2


@pytest.mark.asyncio
async def test_download_stats_tracking():
    stats = DownloadStats()
    assert stats.total == 0

    stats.total = 5
    stats.success = 3
    stats.failed = 2
    stats.errors.append(("r1", "404"))
    assert len(stats.errors) == 1
