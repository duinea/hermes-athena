import pytest
from fastapi.testclient import TestClient

from apps.athena.backend.main import app as athena
from apps.hermes.backend.main import app as hermes
from packages.runtime.api import user


@pytest.mark.parametrize("app,path", [(hermes, "/api/exports"), (athena, "/api/documents")])
def test_private_endpoints(app, path):
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        assert client.get("/health/live").json() == {"status": "ok"}


@pytest.mark.parametrize("app,path", [(hermes, "/api/exports"), (athena, "/api/imports")])
def test_reader_cannot_mutate(app, path):
    app.dependency_overrides[user] = lambda: {"username": "fixture", "role": "cititor"}
    try:
        assert TestClient(app).post(path).status_code == 403
    finally:
        app.dependency_overrides.pop(user)
