import sys
from pathlib import Path

# Make backend/ importable so `from main import app` and `from pipeline.xxx import ...`
_backend = Path(__file__).parent
sys.path.insert(0, str(_backend))


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _keep_real_eval_outputs_untouched(tmp_path, monkeypatch):
    """Tests must never overwrite backend/eval/summary.json or REPORT.md."""
    try:
        import main
    except Exception:  # pragma: no cover - main may not import in isolated tests
        return
    monkeypatch.setattr(main, "_EVAL_DIR", tmp_path / "eval-out")
