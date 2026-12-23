from pathlib import Path

from streamlit.testing.v1 import AppTest

from src import store
from src.core import transform
from src.demo import generate


def test_navigation(tmp_path, monkeypatch):
    url = "sqlite:///" + str(tmp_path / "app.db")
    monkeypatch.setenv("ITSM_DB", url)
    store.load(store.connect(url), *transform(generate(500), "2026-01-01"))
    at = AppTest.from_file(str(Path("app.py").resolve()), default_timeout=120).run()
    assert not at.exception
    at.sidebar.selectbox[0].select("Calendar").run()
    at.sidebar.multiselect[0].select("Orbin Vale").run()
    assert not at.exception and 0 < int(at.metric[0].value) < 500
    at.sidebar.multiselect[0].unselect("Orbin Vale").run()
    at.sidebar.selectbox[0].select("Full history").run()
    for name in at.sidebar.radio[0].options:
        at.sidebar.radio[0].set_value(name).run()
        assert not at.exception, name
