# Changelog

## Unreleased

- Added a Docker Compose dev stack and isolated integration-test profile for
  studio-courses.
- Added HTTP-level integration smoke tests for health, course/chapter/lesson creation,
  default lesson assets, and progress roll-ups.
- Fixed the Postgres migration path for pre-created enum types in `0001`.
- Added Docker ignore files for leaner parent-context service builds.
