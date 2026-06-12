"""Shared fixtures for studio-courses unit/route tests."""

from __future__ import annotations

import pytest
from app import create_app
from app.models import db as _db


@pytest.fixture(scope="session")
def app():
    test_config = {
        "DATABASE_URL": "sqlite:///:memory:",
        "SERVICE_NAME": "studio-courses-test",
        "TODOIST_TEST_API_TOKEN": "",
        "TODOIST_PROD_API_TOKEN": "",
        "TODOIST_RECONCILE_ENABLED": "false",
        "TODOIST_RECONCILE_DRY_RUN": "true",
        "TODOIST_RECONCILE_INTERVAL_SECONDS": 60,
    }
    flask_app = create_app(config=test_config)
    with flask_app.app_context():
        _db.create_all()
    yield flask_app
    with flask_app.app_context():
        _db.drop_all()


@pytest.fixture(autouse=True)
def clean_db(app):
    yield
    with app.app_context():
        for table in reversed(_db.metadata.sorted_tables):
            _db.session.execute(table.delete())
        _db.session.commit()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def default_org(app):
    from app.models import Organization

    with app.app_context():
        org = Organization(key="default", display_name="Default")
        _db.session.add(org)
        _db.session.commit()
        return org.id
