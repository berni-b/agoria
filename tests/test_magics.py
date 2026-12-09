"""Tests for agoria.magics.extension — magic registration."""

import pytest
from IPython.core.interactiveshell import InteractiveShell


@pytest.fixture
def ip():
    """Fresh IPython shell with agoria magics loaded."""
    InteractiveShell.clear_instance()
    shell = InteractiveShell.instance()
    shell.extension_manager.load_extension("agoria.magics")
    yield shell
    InteractiveShell.clear_instance()


class TestMagicRegistration:
    def test_hint_registered_as_cell_magic(self, ip):
        assert "hint" in ip.magics_manager.magics["cell"]

    def test_unlock_registered_as_cell_magic(self, ip):
        assert "unlock" in ip.magics_manager.magics["cell"]

    def test_agoria_problem_registered_as_cell_magic(self, ip):
        assert "agoria_problem" in ip.magics_manager.magics["cell"]

    def test_agoria_problem_registered_as_line_magic(self, ip):
        assert "agoria_problem" in ip.magics_manager.magics["line"]
