# AGENTS.md — studio-courses

Instructions for coding agents working in this repository.

## What this repo is

Flask API + Postgres schema for online training courses: course → chapter → lesson
hierarchy, lesson production tracking, roll-ups. See `MEMORY.md` for decisions,
`TECH-SPEC.md` for schema/API, `TODO.md` for backlog.

## Boundaries (do not violate)

- No standalone-video or playlist concepts — those are studio-videos / studio-playlists.
  Lessons track their own production here; they are not videos-app records.
- Hierarchy is schema-enforced (lesson→chapter→course FKs). Never add parent-flexible or
  `content_type`-style generic structures — that's the monolith design this replaced.
- Progress roll-ups are computed on read, never persisted.
- Chapter/lesson paths are derived from slugs at read time, never stored (only courses
  store `relative_path`).
- Todos, audit, settings, Todoist, observability come from `studio-core` — never
  reimplemented here.

## Commands (container-first)

```bash
docker compose up --build                                   # api :5001, db :5433
docker compose exec -T api uv run pytest -q
docker compose --profile test run --rm integration-tests
docker compose exec -T api uv run alembic upgrade head
docker compose exec -T api uv run alembic revision --autogenerate -m "<msg>"
docker compose exec -T api uv run ruff check .
```

## Hard rules

1. Every schema change is an Alembic migration.
2. Every route is org-scoped (courses directly; chapters/lessons through their course);
   every mutation records an audit event.
3. Reorders are atomic (deferrable uniques, single transaction, dense positions).
4. Tree import stays idempotent on `(organization, abbreviation)` and stays compatible
   with the existing `course.yaml` shape — breaking that shape needs a MEMORY.md entry
   and CLI coordination.
5. Status/asset/lesson-type vocabulary from `studio_core.enums` only.
6. Regenerate `openapi.json` on contract changes; routes ship with tests in the same PR.

## Session workflow

- Start: read `MEMORY.md` and `TODO.md`. End: update both (decisions dated, with why) and
  `CHANGELOG.md` for user-visible changes.
- Commits: imperative subject, body explains why.

## Definition of done

Code + migration + tests green in compose + openapi.json regenerated + TODO/MEMORY/CHANGELOG
updated.
