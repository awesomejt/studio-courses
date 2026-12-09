# studio-courses — TODO

## Phase 0 — Bootstrap
- [~] Scaffold repo: pyproject (uv), Dockerfile, compose (api :5001, pg :5433, test profile), ruff, .gitignore, CI — compose/test profile done; CI pending
- [x] Wire `studio-core` (local path pin); app factory + healthz/metrics/logging
- [x] Alembic 0001: organizations, courses, chapters, lessons, lesson_assets, enums
- [x] studio_core factories: todos (course FK), audit, settings, integration_* (0002)

## Phase 1 — Core API
- [x] Courses CRUD + archive, org scoping, slug/abbreviation uniqueness, audit, tests
- [x] Chapters CRUD + atomic reorder
- [x] Lessons CRUD + atomic reorder + move-to-chapter
- [x] Lesson assets endpoints; default assets auto-created on lesson creation (text/quiz → not_applicable for production assets)
- [x] Derived path resolution on reads — course.relative_path → chapter.path → lesson.path

## Phase 2 — Trees, progress, bulk
- [x] `GET /courses/{id}/progress` roll-up (+ edge-case unit tests)
- [x] Full-tree export / idempotent import (course.yaml-compatible shape; legacy Sections/Lessons with Name/Type keys normalized at import time)
- [x] Bulk endpoints: copy course, copy chapter, bulk lesson update, bulk lesson move (routes_bulk.py; 19 tests)
- [x] Integration-tests container

## Phase 3 — Todoist
- [x] Mount studio_core todoist routes + scheduler; course → project, todos → tasks
- [x] Feature-flagged nested mapping: chapter → section, lesson → task + asset subtasks (off by default; enabled via TODOIST_NESTED_MAPPING=true; POST /integrations/todoist/map-structure; 6 tests)
- [x] Manual connect/sync/reconcile verified against test account

## Phase 4 — Production
- [x] App-owned k8s base (Deployment + Service, `/healthz` probes, deploy-owned secrets)
- [x] Register k8s base in studio-deploy test/prod overlays — vendored at studio-courses-v0.1.0 (see studio-deploy k8s/apps/)
- [x] Migration support: `extra.migrated_from_id` on import; top-level shorthand or nested in extra{}; `GET /courses/by-source?migrated_from_id=` lookup; 8 tests
- [ ] Google Sheets bridge via CSV (stretch)

## Review follow-ups (2026-06-12, see ../REPORT.md)
- [x] Lint: unused import + E741 in routes_todoist_nested.py; test formatting
- [x] migration 0003: unique constraint on integration_mappings (2026-06-12)
- [x] Import: document or implement nested chapters/lessons reconciliation for existing courses (2026-06-14)
- [ ] Run integration-tests profile (PG-backed) in CI

## Review follow-ups (2026-07-12, see ../REPORT.md)
- [ ] Add lint+test CI workflow (.github/workflows/ci.yaml) — repo has release.yaml only; Phase 0 CI item still open
- [ ] Lint: F401 (BytesIO) in tests/test_todoist_nested.py — `ruff check` currently fails; auto-fixable
- [ ] Document loudly in /import Swagger description: re-importing with `chapters` present is full replacement — wipes lesson statuses/asset states and orphans Todoist chapter/lesson mappings (new IDs). Match-by-slug state-preserving reconciliation is a future enhancement.
- [ ] Pagination on GET /courses/ (limit/offset + X-Total-Count)
- [ ] Adopt shared unique_slug helper from studio-core once it exists (Q2; 4 copies in this repo)
- [ ] Readiness endpoint idea (REPORT.md §3.3): GET /courses/{id}/readiness validating Udemy publish minimums (≥5 lectures, ≥30 min video, asset completeness)
