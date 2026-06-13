from __future__ import annotations

from pathlib import Path

import pytest

from src.models.state import GameState, TrainingSample
from src.scraper.storage import DatasetStorage


@pytest.fixture
def storage(tmp_path: Path) -> DatasetStorage:
    return DatasetStorage(output_dir=str(tmp_path / "dataset"))


@pytest.fixture
def sample() -> TrainingSample:
    return TrainingSample(
        replay_id="test-replay-1",
        turn_number=1,
        state=GameState(format="vgc2025"),
        result="win",
    )


def test_initialization(tmp_path: Path):
    s = DatasetStorage(output_dir=str(tmp_path / "mydata"))
    assert s.output_dir.exists()
    assert s.raw_dir.exists()


def test_save_sample(storage: DatasetStorage, sample: TrainingSample):
    path = storage.save_sample(sample)

    assert Path(path).exists()
    content = Path(path).read_text(encoding="utf-8")
    assert "test-replay-1" in content
    assert "turn_number" in content


def test_save_and_load_sample(storage: DatasetStorage, sample: TrainingSample):
    storage.save_sample(sample)

    paths = storage.list_samples(replay_id="test-replay-1")
    assert len(paths) == 1

    loaded = storage.load_sample(paths[0])
    assert loaded.replay_id == "test-replay-1"
    assert loaded.turn_number == 1
    assert loaded.state.format == "vgc2025"
    assert loaded.result == "win"


def test_save_batch(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="batch-test", turn_number=i,
            state=GameState(format="vgc2025"),
        )
        for i in range(3)
    ]
    paths = storage.save_batch(samples)

    assert len(paths) == 3
    assert len(storage.list_samples(replay_id="batch-test")) == 3


def test_jsonl_roundtrip(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="jsonl-test", turn_number=i,
            state=GameState(format="vgc2025"),
        )
        for i in range(5)
    ]
    path = storage.save_jsonl(samples)
    assert Path(path).exists()

    loaded = storage.load_jsonl()
    assert len(loaded) == 5
    assert loaded[0].replay_id == "jsonl-test"
    assert loaded[4].turn_number == 4


def test_append_jsonl(storage: DatasetStorage):
    s1 = TrainingSample(replay_id="r1", turn_number=1, state=GameState())
    s2 = TrainingSample(replay_id="r1", turn_number=2, state=GameState())

    storage.save_jsonl([s1])
    storage.append_jsonl(s2)

    loaded = storage.load_jsonl()
    assert len(loaded) == 2


def test_jsonl_with_limit(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="limit-test", turn_number=i,
            state=GameState(),
        )
        for i in range(10)
    ]
    storage.save_jsonl(samples)

    loaded = storage.load_jsonl(limit=3)
    assert len(loaded) == 3


def test_iter_raw(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="iter-test", turn_number=i,
            state=GameState(),
        )
        for i in range(3)
    ]
    storage.save_batch(samples)

    loaded = list(storage.iter_raw())
    assert len(loaded) == 3


def test_iter_jsonl(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="iter-jsonl", turn_number=i,
            state=GameState(),
        )
        for i in range(3)
    ]
    storage.save_jsonl(samples)

    loaded = list(storage.iter_jsonl())
    assert len(loaded) == 3


def test_mark_processed(storage: DatasetStorage):
    assert not storage.is_processed("replay-1")

    storage.mark_processed("replay-1")
    assert storage.is_processed("replay-1")
    assert not storage.is_processed("replay-2")


def test_mark_processed_multiple(storage: DatasetStorage):
    storage.mark_processed("r1")
    storage.mark_processed("r2")
    storage.mark_processed("r1")

    assert storage.is_processed("r1")
    assert storage.is_processed("r2")
    assert not storage.is_processed("r3")


def test_summary_empty(storage: DatasetStorage):
    stats = storage.summary()
    assert stats.total_samples == 0
    assert stats.total_replays == 0


def test_summary_with_data(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="r1", turn_number=1,
            state=GameState(format="vgc2025"),
            result="win",
        ),
        TrainingSample(
            replay_id="r1", turn_number=2,
            state=GameState(format="vgc2025"),
            result="win",
        ),
        TrainingSample(
            replay_id="r2", turn_number=1,
            state=GameState(format="vgc2024"),
            result="loss",
        ),
    ]
    storage.save_batch(samples)

    stats = storage.summary()
    assert stats.total_samples == 3
    assert stats.total_replays == 2
    assert stats.formats == {"vgc2025": 2, "vgc2024": 1}
    assert stats.results == {"win": 2, "loss": 1}


def test_save_metadata(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="meta", turn_number=i,
            state=GameState(format="vgc2025"),
            result="win",
        )
        for i in range(5)
    ]
    storage.save_batch(samples)

    meta_path = storage.save_metadata()
    assert Path(meta_path).exists()

    import json
    meta = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    assert meta["total_samples"] == 5
    assert meta["total_replays"] == 1


def test_list_samples_filter(storage: DatasetStorage):
    samples_a = [
        TrainingSample(
            replay_id="replay-a", turn_number=i,
            state=GameState(),
        )
        for i in range(2)
    ]
    samples_b = [
        TrainingSample(
            replay_id="replay-b", turn_number=i,
            state=GameState(),
        )
        for i in range(3)
    ]
    storage.save_batch(samples_a + samples_b)

    assert len(storage.list_samples(replay_id="replay-a")) == 2
    assert len(storage.list_samples(replay_id="replay-b")) == 3


def test_split(storage: DatasetStorage):
    samples = [
        TrainingSample(
            replay_id="split", turn_number=i,
            state=GameState(format="vgc2025"),
        )
        for i in range(10)
    ]
    storage.save_batch(samples)

    result = storage.split(train_ratio=0.7, val_ratio=0.15, seed=42)

    assert "train" in result
    assert "val" in result
    assert "test" in result

    train = storage.load_jsonl("train")
    val = storage.load_jsonl("val")
    test = storage.load_jsonl("test")

    assert len(train) == 7
    assert len(val) == 1
    assert len(test) == 2


def test_split_no_data(storage: DatasetStorage):
    storage.split()
    assert len(storage.load_jsonl("train")) == 0
