"""Rauchtest: Baustein „Flächen untereinander“ im Bausteinkatalog (#434, A3), am PC und am Handy.

Den Abstand zwischen zwei Flächen bestimmt erst der Browser; deshalb wird er hier gemessen. Die Seiten, die
den Baustein einbinden, messen ihre eigenen Rauchtests (rauchtests/test_anmeldungen.py, rauchtests/test_kreise.py).
Das Kürzel verweist auf die „Szenarien (30.11.2026)“ in #434. Alle Daten sind erfunden.
"""

import pytest
from playwright.sync_api import Page

from rauchtests.conftest import BASE, login
from rauchtests.test_organisation import _no_side_scroll

pytestmark = pytest.mark.django_db(transaction=True)

EINTRAG = 'section[aria-labelledby="h-flaechenuntereinander"]'


def _abstaende_im_eintrag(page: Page) -> list[int]:
    """Die senkrechten Abstände zwischen den Flächen des Katalogeintrags, in Pixeln."""
    return page.locator(f"{EINTRAG} .a-flaechen").evaluate("""stack => {
        const flaechen = [...stack.children].filter(e => e.classList.contains("a-flaeche"));
        const found = [];
        for (let i = 1; i < flaechen.length; i++) {
            found.push(Math.round(flaechen[i].getBoundingClientRect().top - flaechen[i - 1].getBoundingClientRect().bottom));
        }
        return found;
    }""")


@pytest.mark.bausteinkatalog
@pytest.mark.parametrize("geraet", ["pc", "handy"])
# browser_name steht hier, damit der Test in allen drei Browsern läuft (conftest.py); das Gerät kommt erst im Test.
def test_a3_im_katalog_stehen_20_pixel_zwischen_den_flaechen(request, browser_name, geraet):
    page = request.getfixturevalue(geraet)
    login(page)

    page.goto(f"{BASE}/bausteine/")

    assert _abstaende_im_eintrag(page) == [20]
    _no_side_scroll(page)
