"""studio-courses app factory."""

from __future__ import annotations

from studio_core.app_factory import create_studio_app, read_config
from studio_core.audit import make_audit_model, make_recorder
from studio_core.audit import make_namespace as make_audit_ns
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


def _make_todo_source(TodoItem):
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
            return [
                TodoProxy(
                    id=t.id, title=t.title, is_completed=t.is_completed, updated_at=t.updated_at
                )
                for t in rows
            ]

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


def _lookup_course(course_id: int, org_key: str):
    course = db.session.get(Course, course_id)
    if not course:
        return None
    org = Organization.query.filter_by(key=org_key).first()
    if not org or course.organization_id != org.id:
        return None
    return course


def create_app(config: dict | None = None):
    if config is None:
        config = read_config()

    AuditEvent = make_audit_model(db)
    Setting = make_setting_model(db)
    TodoItem = make_todo_model(db, target_table="courses", target_col="id", fk_attr="course_id")
    Connection = make_connection_model(db)
    Mapping = make_mapping_model(db, Connection)
    SyncState = make_sync_state_model(db, Connection)

    record = make_recorder(db, AuditEvent)
    todo_source = _make_todo_source(TodoItem)

    engine = TodoistEngine(
        db,
        Connection,
        Mapping,
        SyncState,
        todo_source=todo_source,
        get_env_token=lambda env: config.get(f"TODOIST_{env.upper()}_API_TOKEN", ""),
    )

    app = create_studio_app(
        db,
        extra_namespaces=[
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
        ],
        title="Studio Courses API",
        api_version="1.0",
        config=config,
    )
    start_scheduler(app, engine)
    return app
