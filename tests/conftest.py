import re
import socket

import pytest

from bewerbungslotse.store import Store
from bewerbungslotse.web import create_app


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests never talk to the outside world."""
    def blocked(*a, **kw):
        raise AssertionError("network access in a test")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.delenv("BL_SECRET_KEY", raising=False)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data")


@pytest.fixture
def app(store):
    app = create_app(store)
    app.config.update(TESTING=True, RUN_SYNC=True)
    return app


def token(client, path="/login"):
    html = client.get(path, follow_redirects=True).get_data(as_text=True)
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


@pytest.fixture
def client(app):
    """Logged-in client with a `post` helper that adds the CSRF token."""
    c = app.test_client()
    t = token(c, "/setup")
    c.post("/setup", data={"csrf": t, "password": "correct horse battery", "repeat": "correct horse battery"})
    c.csrf = token(c, "/")
    raw_post = c.post

    def post(path, data=None, **kw):
        return raw_post(path, data={"csrf": c.csrf, **(data or {})}, **kw)
    c.post = post
    c.raw_post = raw_post
    return c
