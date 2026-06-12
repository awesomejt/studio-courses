# studio-courses — Technical Specification

## Stack

Python 3.14 · Flask + flask-restx · SQLAlchemy 2.x · Alembic · UV · pytest · PostgreSQL 18.
Shared subsystems from `studio-core` (git-tag pinned).

## Repository layout

```
studio-courses/
  app/
    __init__.py          # app factory + studio_core blueprints
    models.py            # Organization, Course, Chapter, Lesson, LessonAsset (+ core mixins)
    routes_courses.py
    routes_chapters.py
    routes_lessons.py
    routes_bulk.py       # bulk rename/move/reorder/copy
    routes_tree.py       # full-tree import/export
    progress.py          # roll-up computation
    contracts.py
    config.py
  migrations/  tests/  integration-tests/
  compose.yaml           # api :5001 + postgres :5433 + test profile
  k8s/base/              # app-owned Kubernetes base, composed by studio-deploy
  pyproject.toml  openapi.json
```

## Database schema

```sql
CREATE TABLE organizations (              -- same shape family-wide; slug-consistent keys
    id SERIAL PRIMARY KEY,
    key VARCHAR(100) NOT NULL UNIQUE,
    display_name VARCHAR(255) NOT NULL,
    settings JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TYPE course_status AS ENUM
    ('planning','in_production','publishing','published','archived');
CREATE TYPE lesson_status AS ENUM
    ('planning','scripting','recording','editing','publishing','captioning','completed');
CREATE TYPE lesson_type AS ENUM ('presentation','screen','document','quiz','text');

CREATE TABLE courses (
    id              SERIAL PRIMARY KEY,
    organization_id INTEGER NOT NULL REFERENCES organizations(id),
    title           VARCHAR(255) NOT NULL,
    abbreviation    VARCHAR(20) NOT NULL,
    slug            VARCHAR(255) NOT NULL,
    description     TEXT,
    category        VARCHAR(100),
    target_platform VARCHAR(50) NOT NULL DEFAULT 'udemy',
    status          course_status NOT NULL DEFAULT 'planning',
    instructors     JSONB NOT NULL DEFAULT '[]',      -- [{name, email}] — shared shape
    relative_path   TEXT,                             -- courses/<slug>
    extra           JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (organization_id, abbreviation),
    UNIQUE (organization_id, slug)
);

CREATE TABLE chapters (
    id         SERIAL PRIMARY KEY,
    course_id  INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title      VARCHAR(255) NOT NULL,
    slug       VARCHAR(255) NOT NULL,
    position   INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (course_id, position) DEFERRABLE INITIALLY DEFERRED,
    UNIQUE (course_id, slug)
);

CREATE TABLE lessons (
    id               SERIAL PRIMARY KEY,
    chapter_id       INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    title            VARCHAR(255) NOT NULL,
    short_name       VARCHAR(100),
    slug             VARCHAR(255) NOT NULL,
    lesson_type      lesson_type NOT NULL DEFAULT 'presentation',
    status           lesson_status NOT NULL DEFAULT 'planning',
    instructors      JSONB NOT NULL DEFAULT '[]',
    duration_seconds INTEGER,
    position         INTEGER NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (chapter_id, position) DEFERRABLE INITIALLY DEFERRED,
    UNIQUE (chapter_id, slug)
);

CREATE TYPE asset_type AS ENUM
    ('outline','script','audio_recording','audio_editing','video_recording',
     'video_editing','illustrations','titles','captions');
CREATE TYPE asset_state AS ENUM
    ('not_applicable','not_started','in_progress','blocked','done');

CREATE TABLE lesson_assets (
    id         SERIAL PRIMARY KEY,
    lesson_id  INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    asset_type asset_type NOT NULL,
    state      asset_state NOT NULL DEFAULT 'not_started',
    notes      TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (lesson_id, asset_type)
);

-- todos / audit_events / settings / integration_* from studio_core factories
-- (todos FK target: courses(id) — course-level only, matching current behavior).
```

Design notes:
* Org scoping cascades structurally: lessons/chapters reach their org through the course —
  no per-row `organization` column to drift, and cross-org parenting is unrepresentable.
* Relative paths for chapters/lessons are derived (`course.relative_path + slugs`), not
  stored — removes the monorepo's `compute_path` cascade-staleness class of bugs. Only
  courses store a path root.
* Deferrable uniques on positions → atomic reorders, same pattern as studio-playlists.

## API surface

| Method & path | Purpose |
|---|---|
| `GET/POST /courses/` · `GET/PUT/DELETE /courses/{id}` · `POST /courses/{id}/archive` | course CRUD |
| `GET /courses/{id}/progress` | computed roll-up (per chapter + overall) |
| `GET/POST /courses/{id}/chapters` · `PUT/DELETE /chapters/{id}` | chapter CRUD |
| `PUT /courses/{id}/chapters/order` | atomic chapter reorder |
| `GET/POST /chapters/{id}/lessons` · `GET/PUT/DELETE /lessons/{id}` | lesson CRUD |
| `PUT /chapters/{id}/lessons/order` | atomic lesson reorder |
| `POST /lessons/{id}/move` | move to another chapter (append) |
| `GET /lessons/{id}/assets` · `PUT /lessons/{id}/assets/{asset_type}` | asset progress |
| `POST /bulk/rename` · `/bulk/move` · `/bulk/reorder` · `/bulk/copy` | JSON-list bulk ops (CLI feeds these from CSV) |
| `GET /courses/{id}/export` · `POST /courses/import` | full-tree export / idempotent import (org+abbreviation) |
| todos / audit / settings / todoist / healthz / metrics | studio_core |

Tree import shape mirrors the existing `course.yaml` (Sections→Chapters, Lessons), so
current YAML files keep working through the CLI translation layer.

## Testing & CI

pytest per route + `progress.py` unit tests (roll-up edge cases: empty chapters,
all-not-applicable assets); compose `test` profile integration tests; ruff; openapi drift
check; image build.

## Kubernetes

The app-owned base is environment-neutral. `studio-deploy` owns namespaces, ingress,
Postgres, and secret generation, then references this base by immutable release tag. The
base exposes a ClusterIP Service on port 5001, uses `/healthz` readiness and liveness
probes, and reads `DATABASE_URL` from `studio-app-secrets/COURSES_DATABASE_URL`.

## Configuration (env)

`DATABASE_URL`, Todoist vars (same contract as siblings).
