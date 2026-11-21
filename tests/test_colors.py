"""Terminal colours (toolkit/colors.py)."""

import pytest

from toolkit.colors import Colors, forced_colors, set_enabled


@pytest.mark.parametrize("enabled", [True, False])
def test_forced_colors_restores_the_previous_state(enabled):
    before = bool(Colors.RESET)
    try:
        set_enabled(enabled)
        with pytest.raises(RuntimeError), forced_colors():
            assert Colors.RED
            raise RuntimeError
        assert bool(Colors.RED) is enabled
    finally:
        set_enabled(before)
