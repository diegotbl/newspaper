import datetime as dt
import json
import shutil
from pathlib import Path

import pytest

from nuntius import context as context_mod
from nuntius import state as state_mod
from nuntius.config import load_config
from nuntius.context import build_context

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def cfg():
    return load_config()


@pytest.fixture
def tmp_repo(tmp_path, monkeypatch):
    """Point editions/ and state/ to a temp dir so tests never touch the repo."""
    monkeypatch.setattr(context_mod, "EDITIONS_DIR", tmp_path / "editions")
    monkeypatch.setattr(state_mod, "STATE_DIR", tmp_path / "state")
    return tmp_path


@pytest.fixture
def ctx(cfg, tmp_repo):
    return build_context(cfg, dt.date(2026, 12, 6))


@pytest.fixture
def weather_raw():
    return json.loads((FIX / "open_meteo_sample.json").read_text())
