# Changelog

All notable changes to this project will be documented in this file.

## [0.9.0](https://github.com/wlad031/common-python/releases/tag/v0.9.0)

### Added
- Optional captions, caption entities and inline keyboards for Telegram photos.

## [0.8.0](https://github.com/wlad031/common-python/releases/tag/v0.8.0)

### Added
- Telegram photo sending with the same client-side throttling as text messages.

## [0.7.0](https://github.com/wlad031/common-python/releases/tag/v0.7.0)

### Added
- Parameterized TT-RSS feed and headline pages, safe feed iteration, article retrieval, and mark-as-read operations.

## [0.6.0](https://github.com/wlad031/common-python/releases/tag/v0.6.0)

### Added
- Synchronous Telegram Bot API client with safe error reporting and rate-limit handling.
- Tiny Tiny RSS API client with authentication and expired-session renewal.
- Shared Textual table presentation, column state, and configurable table TUI support.

## [0.5.2](https://github.com/wlad031/common-python/releases/tag/v0.5.2)

### Added
- Ordered multi-file YAML/TOML config overlays for system, user, and profile settings.

## [0.5.1](https://github.com/wlad031/common-python/releases/tag/v0.5.1)

### Added
- Explicit-path config loading for CLI `--config` options.
- Safe, minimal `.env` loading.

## [0.5.0](https://github.com/wlad031/common-python/releases/tag/v0.5.0)

### Added
- XDG YAML/TOML config loading with deep-merged defaults.
- Configurable Textual binding IDs via `CommonApp`.

## [0.2.1](https://github.com/wlad031/common-python/releases/tag/v0.2.1) - 2025-02-21

This release doesn't have any significant changes, just some more logging for authentication debugging.

## [0.2.0](https://github.com/wlad031/common-python/releases/tag/v0.2.0) - 2025-02-18

### Added
- Authentication can now be disabled by setting `AUTH_ENABLED` environment variable to `false` (default).

### Deprecated
- `X-Api-Key` header is deprecated in favor of `Authorization` header with `token api_key` format

## [0.1.0](https://github.com/wlad031/common-python/releases/tag/v0.1.0) - 2025-02-12

### Added
- Initial release of common-python
- Blueprint for health check endpoint
  `GET /health` which returns `200 {"status": "healthy"}`
- Common logging configuration
- Logging for incoming requests
- Decorator for API key authentication
  Uses `X-Api-Key` header, acceptable keys are loaded from file configurable via `API_KEYS_FILE` environment variable


