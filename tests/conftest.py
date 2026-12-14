from pathlib import Path

import pytest

from contextzen.app import build_tools
from contextzen.models import Fixture, Settings
from contextzen.plugin_loader import PluginRegistry, load_workspace
from contextzen.tools import ResearchTools

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace() -> tuple[Settings, PluginRegistry, Fixture]:
    return load_workspace(ROOT)


@pytest.fixture
def tools(workspace: tuple[Settings, PluginRegistry, Fixture]) -> ResearchTools:
    settings, plugin, fixture = workspace
    result, _ = build_tools(ROOT, settings, plugin, fixture)
    return result
