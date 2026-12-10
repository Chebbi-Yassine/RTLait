"""Test de fumée de l'interface : chaque page s'affiche sans exception après un run complet."""
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[1] / "app"


def test_pages_load_after_run():
    home = AppTest.from_file(str(APP / "Accueil.py"), default_timeout=180)
    home.run()
    assert not home.exception
    home.button[0].click().run()
    assert not home.exception
    runs, last = home.session_state["runs"], home.session_state["last_run_id"]
    assert runs[last].status == "complet"
    for page in sorted((APP / "pages").glob("*.py")):
        at = AppTest.from_file(str(page), default_timeout=180)
        at.session_state["runs"] = runs
        at.session_state["last_run_id"] = last
        at.run()
        assert not at.exception, f"{page.name}: {[e.value for e in at.exception]}"
