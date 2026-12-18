import pytest

from app.storage import validate_worker_storage


def test_worker_disabled_does_not_require_persistent_volume():
    validate_worker_storage(False, {})


def test_worker_rejects_serverless_filesystem(tmp_path):
    with pytest.raises(RuntimeError, match="cannot run on Vercel"):
        validate_worker_storage(True, {"VERCEL": "1", "GMAI_DATA_DIR": str(tmp_path)})


def test_worker_requires_explicit_data_directory():
    with pytest.raises(RuntimeError, match="requires GMAI_DATA_DIR"):
        validate_worker_storage(True, {})


def test_worker_requires_absolute_persistent_directory():
    with pytest.raises(RuntimeError, match="must be an absolute path"):
        validate_worker_storage(True, {"GMAI_DATA_DIR": "data"})


def test_worker_accepts_explicit_absolute_volume(tmp_path):
    validate_worker_storage(True, {"GMAI_DATA_DIR": str(tmp_path)})
