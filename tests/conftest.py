import pytest
from fastapi.testclient import TestClient

from insurance_api import create_app


@pytest.fixture
def api():
    return TestClient(create_app())


@pytest.fixture
def db(api):
    return api.app.state.db
