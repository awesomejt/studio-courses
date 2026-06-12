"""Feature-flagged nested Todoist structure mapping for studio-courses.

Activated when TODOIST_NESTED_MAPPING=true (default: false).

Mapping shape:
    Course      → Todoist Project   (via map-courses endpoint; existing)
    Chapter     → Todoist Section   (within the course's project)
    Lesson      → Todoist Task      (within the chapter's section)
    LessonAsset → Todoist Sub-task  (child of lesson task; opt-in via include_assets)
"""

from __future__ import annotations

from flask import request
from flask_restx import Namespace, Resource

from .models import Chapter, Course, Lesson, Organization, db


def make_nested_todoist_ns(engine, *, path: str = "/integrations/todoist") -> Namespace:
    ns = Namespace(
        path.strip("/") + "-nested",
        description="Nested course structure → Todoist sections/tasks",
        path=path,
    )

    @ns.route("/map-structure")
    class _MapStructure(Resource):
        def post(self):
            """Map chapters→sections, lessons→tasks (optionally assets→subtasks).

            Body:
                course_id      int       required — local course ID
                organization   str       org key (falls back to header/default)
                environment    str       "test" or "prod" (default: "test")
                dry_run        bool      default true
                include_assets bool      also map lesson assets as subtasks (default false)
            """
            data = request.get_json() or {}
            course_id = data.get("course_id")
            if not course_id:
                ns.abort(400, "course_id is required")

            org_key = (data.get("organization") or "").strip()
            environment = (data.get("environment") or "test").strip()
            dry_run = bool(data.get("dry_run", True))
            include_assets = bool(data.get("include_assets", False))

            # Resolve organization
            if not org_key:
                from studio_core.orgs import request_organization
                org_key = request_organization() or ""
            if not org_key:
                ns.abort(400, "organization is required")

            org = Organization.query.filter_by(key=org_key).first()
            if not org:
                ns.abort(404, f"Organization '{org_key}' not found")

            course = db.session.get(Course, int(course_id))
            if not course or course.organization_id != org.id:
                ns.abort(404, f"Course {course_id} not found in org '{org_key}'")

            # Course must already have a project mapping
            project_id = engine.get_project_id(org_key, environment, "course", course.id)
            if not project_id:
                ns.abort(400, (
                    f"Course {course_id} has no Todoist project mapping for "
                    f"environment '{environment}'. Run map-courses first."
                ))

            report: dict = {
                "course_id": course.id,
                "course_title": course.title,
                "organization": org_key,
                "environment": environment,
                "dry_run": dry_run,
                "project_id": project_id,
                "include_assets": include_assets,
                "chapters": {},
            }

            chapters = (
                Chapter.query.filter_by(course_id=course.id)
                .order_by(Chapter.position)
                .all()
            )

            # Step 1: map chapters → sections
            chapter_entities = [
                {"entity_type": "chapter", "entity_id": c.id, "name": c.title}
                for c in chapters
            ]
            section_report = engine.map_sections(
                org_key,
                environment,
                project_id=project_id,
                entities=chapter_entities,
                dry_run=dry_run,
            )
            report["sections"] = section_report

            # Step 2: for each chapter, map lessons → tasks within the section
            for chapter in chapters:
                section_id = engine.get_section_id(
                    org_key, environment, "chapter", chapter.id
                )

                lessons = (
                    Lesson.query.filter_by(chapter_id=chapter.id)
                    .order_by(Lesson.position)
                    .all()
                )
                lesson_entities = [
                    {
                        "entity_type": "lesson",
                        "entity_id": lesson.id,
                        "name": lesson.title,
                        "section_id": section_id,
                        "parent_id": None,
                    }
                    for lesson in lessons
                ]
                lesson_report = engine.map_tasks(
                    org_key,
                    environment,
                    project_id=project_id,
                    entities=lesson_entities,
                    dry_run=dry_run,
                )
                chapter_entry: dict = {"lessons": lesson_report}

                # Step 3 (optional): map lesson assets → subtasks
                if include_assets:
                    asset_subtask_reports = []
                    for lesson in lessons:
                        lesson_task_id = engine.get_task_id(
                            org_key, environment, "lesson", lesson.id
                        )
                        applicable_assets = [
                            a for a in lesson.assets if a.state != "not_applicable"
                        ]
                        asset_entities = [
                            {
                                "entity_type": "lesson_asset",
                                "entity_id": a.id,
                                "name": a.asset_type.replace("_", " ").title(),
                                "section_id": None,
                                "parent_id": lesson_task_id,
                            }
                            for a in applicable_assets
                        ]
                        if asset_entities:
                            ar = engine.map_tasks(
                                org_key,
                                environment,
                                project_id=project_id,
                                entities=asset_entities,
                                dry_run=dry_run,
                            )
                            asset_subtask_reports.append({
                                "lesson_id": lesson.id,
                                "lesson_title": lesson.title,
                                "result": ar,
                            })
                    chapter_entry["asset_subtasks"] = asset_subtask_reports

                report["chapters"][str(chapter.id)] = chapter_entry

            return report, 200

    return ns
