The changelog format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

This project uses [Semantic Versioning](https://semver.org/) - MAJOR.MINOR.PATCH

# Changelog

## 1.0.1 (2027-01-01)


### Fixed

- Fixed the `grafana4` functions `get_dashboard`, `delete_dashboard`, `update_datasource`, `delete_datasource` and `get_org_address` against current Grafana versions, which removed the slug-based dashboard endpoints, the ID-based datasource endpoints and `/api/org/address`. `get_dashboard` returned `None` for every dashboard, which also made the `grafana4_dashboard` state believe the dashboard did not exist. `get_dashboard` and `delete_dashboard` now also accept the dashboard UID.

## v1.0.0 (2024-08-19)

Initial release of `saltext-grafana`. This release tracks the functionality in the core Salt code base as of version 3007.1.
