"""Shared test setup."""
import pytest

from app.mcp_server import tools


def pytest_configure(config):
    config.addinivalue_line("markers", "user_files: the test edits the user's own pantry/kitchen (in a temporary folder)")


@pytest.fixture(autouse=True)
def demo_pantry_and_kitchen(request, monkeypatch):
    """Tests run on the demo pantry and kitchen in git, never on a user's own edits (data/*.local.csv)."""
    if request.node.get_closest_marker("user_files") is None:
        monkeypatch.setattr(tools, "_user_file", lambda name, folder=None: f"{name}.csv")
