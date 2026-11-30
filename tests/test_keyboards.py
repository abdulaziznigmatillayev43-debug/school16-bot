import pytest

from src.keyboards.main import MENUS, panel_keyboard, role_keyboard, ticket_menu_keyboard
from src.utils.i18n import make_translator

t = make_translator("uz")


@pytest.mark.parametrize("role", [r.value for r in MENUS])
def test_panel_has_home_button_and_valid_callbacks(role):
    kb = panel_keyboard(role, t)
    assert kb.inline_keyboard[-1][0].callback_data == "nav:home"
    for row in kb.inline_keyboard:
        for button in row:
            assert button.callback_data and len(button.callback_data.encode()) <= 64


def test_role_keyboard_has_four_roles():
    data = [b.callback_data for row in role_keyboard(t).inline_keyboard for b in row]
    assert {"role:student", "role:teacher", "role:parent", "role:admin"} <= set(data)


def test_ticket_menu_has_track():
    data = [b.callback_data for row in ticket_menu_keyboard(t).inline_keyboard for b in row]
    assert "ticket:track" in data
