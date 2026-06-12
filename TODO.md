# studio-courses — TODO

## Phase 0 — Bootstrap
- [ ] Scaffold repo: pyproject (uv), Dockerfile, compose (api :5001, pg :5433, test profile), ruff, .gitignore, CI
- [x] Wire `studio-core` (local path pin); app factory + healthz/metrics/logging
- [x] Alembic 0001: organizations, courses, chapters, lessons, lesson_assets, enums
- [x] studio_core factories: todos (course FK), audit, settings, integration_* (0002)

## Phase 1 — Core API
- [x] Courses CRUD + archive, org scoping, slug/abbreviation uniqueness, audit, tests
- [x] Chapters CRUD + atomic reorder
- [ ] Lessons CRUD + atomic reorder + move-to-chapter
- [~] Lesson assets endpoints; default instructor/lesson-type from settings — asset endpoints done; lesson defaults pending lesson CRUD
- [~] Derived path resolution on reads — chapter/lesson model properties added; lesson routes still pending

## Phase 2 — Trees, progress, bulk
- [x] `GET /courses/{id}/progress` roll-up (+ edge-case unit tests)
- [ ] Full-tree export / idempotent import (course.yaml-compatible shape; port shaping tests from monorepo `test_hierarchy.py` cases)
- [ ] Bulk endpoints: rename, move, reorder, copy (deep-copy chapter/course)
- [ ] Integration-tests container

## Phase 3 — Todoist
- [~] Mount studio_core todoist routes + scheduler; course → project, todos → tasks — routes/todo sync verified live; project mapping still pending
- [ ] Feature-flagged nested mapping: chapter → section, lesson → task + asset subtasks (off by default)
- [x] Manual connect/sync/reconcile verified against test account

## Phase 4 — Production
- [ ] k8s base + overlays; register in studio-deploy
- [ ] Migration support: `extra.migrated_from_id` on import (refactor MIGRATION-PLAN.md)
- [ ] Google Sheets bridge via CSV (stretch)
