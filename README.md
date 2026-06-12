# studio-courses

API and database for managing **online training courses**: the course → chapter → lesson
hierarchy, lesson production tracking, progress roll-ups, todos, and Todoist sync.

Part of the Creator Studio family. Fully independent of the other apps — a lesson's video
production is tracked *here*, not in studio-videos (see refactor RECOMMENDATIONS.md §3).

| | |
|---|---|
| Status | planned — built last of the three apps, when the template is proven |
| Stack | Python 3.14, Flask + flask-restx, SQLAlchemy, Alembic, UV, pytest, Postgres 18 |
| API port | 5001 (dev) |
| Depends on | [studio-shared](../studio-shared/) → `studio-core` Python package |
| Consumed by | studio-cli, studio-web |

## Documents

* [REQUIREMENTS.md](REQUIREMENTS.md) — what it must do
* [TECH-SPEC.md](TECH-SPEC.md) — schema, API surface, layout, testing
* [AGENTS.md](AGENTS.md) — workflow instructions for coding agents
* [TODO.md](TODO.md) — phased backlog
* [MEMORY.md](MEMORY.md) — seeded decisions and context
* [project.yaml](project.yaml) — machine-readable project metadata

## Deployment

`k8s/base` contains the app-owned Kubernetes base consumed by `studio-deploy`. The base
expects deploy-owned secrets named `studio-app-secrets` with `COURSES_DATABASE_URL`,
`COURSES_TODOIST_TEST_API_TOKEN`, and `COURSES_TODOIST_PROD_API_TOKEN`.

Validate the base with:

```bash
kubectl kustomize k8s/base
```

## Origin

The core of the original `course-management` monorepo. The old design flattened
course/chapter/lesson into one `content_items` table with a self-FK — hierarchy rules
lived in app code. Here the hierarchy is three tables with real foreign keys, so invalid
structures are unrepresentable.
