# MEMORY — studio-courses

Durable context for agents and future sessions. Append decisions with dates; read at
session start (per AGENTS.md).

## Identity

- Owns the course → chapter → lesson hierarchy and lesson production tracking. The
  largest Creator Studio app; built last so the template (proven in studio-videos and
  studio-playlists) is stable.
- Siblings: studio-videos, studio-playlists (both unrelated at the data level),
  studio-cli / studio-web (clients), studio-shared (`studio-core`), studio-deploy.
- Born 2026-06-11 from the `course-management` monorepo refactor (blueprint in that
  repo's `refactor/` folder). This domain *was* the monorepo's core.

## Decisions

- **2026-06-11 — Three typed tables with real FKs** replace the monorepo's
  `content_items` self-FK design. Cross-org parenting and lesson-parents-course bugs
  become unrepresentable; the old app-code validation layer disappears.
- **2026-06-11 — Lessons are not studio-videos records.** Lesson production tracking is
  internal; a future "promote lesson to standalone video" workflow may create a
  studio-videos record explicitly.
- **2026-06-11 — Derived paths.** Only courses store `relative_path`; chapter/lesson
  paths come from slugs at read time (kills the monorepo's `compute_path` cascade-staleness
  bugs). Numbered prefixes (`01_intro`) are CLI presentation at scaffold time.
- **2026-06-11 — Roll-ups computed, never stored.**
- **2026-06-11 — Todos are course-level only** (matches monorepo behavior — todos were
  never allowed on chapters/lessons). Lesson-level task tracking belongs to the Todoist
  nested mapping, not local todos.
- **2026-06-11 — course.yaml compatibility.** The existing YAML import shape (see
  monorepo `example.yaml`: Sections/Lessons with Name/ShortName/Type) keeps working via
  CLI translation.

- **2026-06-12 — Suite review (see ../REPORT.md).** Courses came out cleanest of the
  three services (validation already done right). Only lint fixes applied here (unused
  import, E741 `l` → `lesson` in routes_todoist_nested.py, test formatting). Open note:
  course import ignores nested chapters/lessons when the course already exists —
  migration tooling compensates via child endpoints.

## Operator context

- Solo developer (Jason): Flask advanced, Go comfortable, React novice. Container-first
  validation. Homelab k3s. Todoist local-first sync. Existing real course data (e.g.
  "Git Going Fast") migrates per refactor MIGRATION-PLAN.md.

## Implementation state

- **2026-06-12 — Phase 0 scaffold partially verified.** App factory, studio-core
  namespaces, and Alembic migrations 0001/0002 are present and lint-clean. Added the
  first offline pytest suite: health/metrics, organization/course/chapter/lesson/asset
  model creation, mounted course-level todos, `default_assets_for_lesson`, and pure
  progress roll-up helpers. 9 tests pass; ruff clean. Remaining Phase 0 gap: compose
  file/test profile, `.gitignore`, and CI metadata.
- **2026-06-12 — Todoist route live check passed.** Using the test token from the parent
  `.env` (legacy `TODO_API_DEV_TOKEN` fallback), verified mounted Todoist routes for
  course-level todos: status, connect, dry-run sync, live sync, dry-run reconcile, and
  remote task cleanup against Todoist API v1. Course → Todoist project mapping remains
  a TODO; current verified behavior maps course todos to Todoist tasks.
- **2026-06-12 — Course root API implemented.** Added `/courses/` CRUD, detail,
  archive/delete guard, filters (`status`, `category`, `platform`, `q`), org scoping,
  slug generation/collision handling, abbreviation uniqueness checks, audit events,
  `/courses/{id}/progress`, generated `openapi.json`, and drift coverage. Offline
  suite: 29 tests pass; ruff clean. Next Phase 1 target: chapters CRUD + atomic reorder.
- **2026-06-12 — Chapter API implemented.** Added `/courses/{id}/chapters`
  list/create, `/chapters/{id}` get/update/delete, and
  `/courses/{id}/chapters/order` atomic reorder using the same two-phase SQLite-safe
  position update pattern as playlists. Chapter delete compacts later positions, all
  mutations audit, org scoping traverses chapter → course, and duplicate positions
  return 409. `Chapter.path` and `Lesson.path` derive from course/chapter slugs for
  read models. Regenerated `openapi.json`; offline suite: 45 tests pass; ruff clean.
  Next Phase 1 target: lessons CRUD + move-to-chapter.
- **2026-06-12 — Lesson asset endpoints implemented.** Added
  `/lessons/{id}/assets` and `/lessons/{id}/assets/{asset_type}` with org scoping via
  lesson → chapter → course, shared `AssetType`/`AssetState` validation, upsert
  semantics, notes support, and audit events. Regenerated `openapi.json`; offline suite:
  54 tests pass; ruff clean. Remaining related work: lesson CRUD should create default
  asset rows and apply default instructor/lesson-type settings.
- **2026-06-12 — Compose integration-test path implemented.** Added `compose.yaml`
  with dev `api`/`postgres` services and an isolated `test` profile
  (`api-test`, `postgres-test`, `integration-tests`). Fixed `Dockerfile.test` to target
  studio-courses, added HTTP smoke tests for health + course/chapter/lesson/assets/
  progress, added `.dockerignore`, and added `gunicorn` as a runtime dependency. The API
  container now runs Alembic migrations before gunicorn; this exposed and fixed a
  Postgres-only enum duplication bug in migration `0001` by binding columns to
  pre-created enum types. Verification: 115 offline tests pass, Ruff clean, compose
  integration profile 2 tests pass. Remaining Phase 0 scaffold gap: CI metadata.
- **2026-06-12 — App-owned Kubernetes base added.** `k8s/base` now defines the
  `studio-courses` Deployment and ClusterIP Service for studio-deploy to compose by
  release tag. The Deployment uses the image location
  `ghcr.io/awesomejt/studio-courses:0.1.0`, relies on the Dockerfile command to run
  Alembic before gunicorn, uses `/healthz` probes on port 5001, and reads
  `COURSES_DATABASE_URL` and Todoist tokens from deploy-owned `studio-app-secrets`.
  Deploy overlay registration remains pending until a release tag exists to pin.

## Gotchas / open questions

- Old lesson `asset_progress` JSONB had free-text values (`draft`, `pending`, ...) —
  migration normalizes to the shared enum; expect a review report.
- `quiz`/`text` lesson types default production-heavy assets to `not_applicable` on
  creation; keep migration reports explicit when old free-text asset progress maps into
  this stricter enum vocabulary.
- The k8s base is buildable on its own, but deploy overlays should not reference it from
  a floating branch. Add the remote kustomize ref only after `studio-courses-v...` is
  tagged and pushed.
