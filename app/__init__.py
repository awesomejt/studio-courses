"""studio-courses app factory."""

from __future__ import annotations

from flask import request
from flask_restx import Namespace, Resource
from studio_core.app_factory import create_studio_app, read_config
from studio_core.audit import make_audit_model, make_recorder
from studio_core.audit import make_namespace as make_audit_ns
from studio_core.orgs import request_organization
from studio_core.settings import make_namespace as make_settings_ns
from studio_core.settings import make_setting_model
from studio_core.todoist.engine import TodoistEngine, TodoProxy
from studio_core.todoist.models import (
    make_connection_model,
    make_mapping_model,
    make_sync_state_model,
)
from studio_core.todoist.routes import make_namespace as make_todoist_ns
from studio_core.todoist.scheduler import start_scheduler
from studio_core.todos import make_namespace as make_todos_ns
from studio_core.todos import make_todo_model

from .models import Course, Organization, db
from .routes_assets import make_namespace as make_assets_ns
from .routes_bulk import make_bulk_chapters_namespace, make_bulk_courses_namespace
from .routes_chapters import make_chapters_namespace, make_course_chapters_namespace
from .routes_courses import make_namespace as make_courses_ns
from .routes_lessons import make_chapter_lessons_namespace, make_lessons_namespace
from .routes_todoist_nested import make_nested_todoist_ns


def _make_todo_source(TodoItem, Mapping, engine_ref: list):
    """Build a CourseTodoSource that includes Todoist project_id when available.

    engine_ref is a single-element list filled after engine construction to
    avoid a circular dependency (todo_source needs engine, engine needs todo_source).
    """

    class CourseTodoSource:
        def list_todos(self, organization: str) -> list[TodoProxy]:
            org = Organization.query.filter_by(key=organization).first()
            if not org:
                return []
            rows = (
                TodoItem.query.join(Course, Course.id == TodoItem.course_id)
                .filter(Course.organization_id == org.id)
                .all()
            )
            proxies = []
            engine = engine_ref[0] if engine_ref else None
            for t in rows:
                project_id: str | None = None
                if engine:
                    # Try both test and prod environments; prefer test.
                    for env in ("test", "prod"):
                        pid = engine.get_project_id(
                            organization, env, "course", t.course_id
                        )
                        if pid:
                            project_id = pid
                            break
                proxies.append(TodoProxy(
                    id=t.id,
                    title=t.title,
                    is_completed=t.is_completed,
                    updated_at=t.updated_at,
                    project_id=project_id,
                ))
            return proxies

        def get_todo(self, todo_id: int) -> TodoProxy | None:
            t = db.session.get(TodoItem, todo_id)
            if not t:
                return None
            return TodoProxy(
                id=t.id, title=t.title, is_completed=t.is_completed, updated_at=t.updated_at
            )

        def update_todo(self, todo_id: int, *, title: str, is_completed: bool) -> None:
            t = db.session.get(TodoItem, todo_id)
            if t:
                t.title = title
                t.is_completed = is_completed

    return CourseTodoSource()


def _make_map_courses_ns(engine, *, path: str = "/integrations/todoist") -> Namespace:
    """Convenience endpoint: map all courses in an org to Todoist projects."""
    ns = Namespace(
        path.strip("/") + "-courses",
        description="Course-to-Todoist project mapping",
        path=path,
    )

    @ns.route("/map-courses")
    class _MapCourses(Resource):
        def post(self):
            """Create a Todoist project for each unmapped course in the organization."""
            data = request.get_json() or {}
            org_key = (data.get("organization") or request_organization() or "").strip()
            if not org_key:
                ns.abort(400, "organization is required")
            dry_run = bool(data.get("dry_run", True))
            environment = (data.get("environment") or "test").strip()

            org = Organization.query.filter_by(key=org_key).first()
            if not org:
                ns.abort(404, f"Organization '{org_key}' not found")

            courses = Course.query.filter_by(organization_id=org.id).all()
            entities = [
                {"entity_type": "course", "entity_id": c.id, "name": c.title}
                for c in courses
            ]
            try:
                return engine.map_projects(
                    organization=org_key,
                    environment=environment,
                    entities=entities,
                    dry_run=dry_run,
                ), 200
            except ValueError as exc:
                ns.abort(400, str(exc))
            except Exception as exc:
                ns.abort(502, str(exc))

    return ns


def _lookup_course(course_id: int, org_key: str):
    course = db.session.get(Course, course_id)
    if not course:
        return None
    org = Organization.query.filter_by(key=org_key).first()
    if not org or course.organization_id != org.id:
        return None
    return course


def _is_truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("1", "true", "yes", "on")


def create_app(config: dict | None = None):
    if config is None:
        config = read_config()

    nested_mapping_enabled = _is_truthy(config.get("TODOIST_NESTED_MAPPING", False))

    AuditEvent = make_audit_model(db)
    Setting = make_setting_model(db)
    TodoItem = make_todo_model(db, target_table="courses", target_col="id", fk_attr="course_id")
    Connection = make_connection_model(db)
    Mapping = make_mapping_model(db, Connection)
    SyncState = make_sync_state_model(db, Connection)

    record = make_recorder(db, AuditEvent)

    # engine_ref is filled after construction to break the circular dependency.
    engine_ref: list = []
    todo_source = _make_todo_source(TodoItem, Mapping, engine_ref)

    engine = TodoistEngine(
        db,
        Connection,
        Mapping,
        SyncState,
        todo_source=todo_source,
        get_env_token=lambda env: config.get(f"TODOIST_{env.upper()}_API_TOKEN", ""),
    )
    engine_ref.append(engine)

    extra_ns = [
        make_courses_ns(record),
        make_course_chapters_namespace(record),
        make_chapters_namespace(record),
        make_chapter_lessons_namespace(record),
        make_lessons_namespace(record),
        make_assets_ns(record),
        make_bulk_courses_namespace(),
        make_bulk_chapters_namespace(),
        make_audit_ns(db, AuditEvent),
        make_todos_ns(db, TodoItem, record, lookup_parent=_lookup_course),
        make_settings_ns(db, Setting, record),
        make_todoist_ns(engine),
        _make_map_courses_ns(engine),
    ]
    if nested_mapping_enabled:
        extra_ns.append(make_nested_todoist_ns(engine))

    app = create_studio_app(
        db,
        extra_namespaces=extra_ns,
        title="Studio Courses API",
        api_version="1.0",
        config=config,
    )
    start_scheduler(app, engine)
    return app
