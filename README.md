# common-python

[![License](https://img.shields.io/github/license/wlad031/common-python)](https://github.com/wlad031/common-python/blob/master/LICENSE)
[![GitHub release](https://img.shields.io/github/v/release/wlad031/common-python)](https://github.com/wlad031/common-python/releases)

Small, dependency-light utilities for personal Python services. Keep shared modules focused on reusable primitives rather than application policy.

## Install

Pin consumers to a release tag:

```bash
uv add "common-python @ git+https://github.com/wlad031/common-python.git@v0.9.0"
```

Core install has no third-party dependencies. Optional features:

```bash
uv add "common-python[flask] @ git+https://github.com/wlad031/common-python.git@v0.9.0"
uv add "common-python[lua] @ git+https://github.com/wlad031/common-python.git@v0.9.0"
uv add "common-python[config] @ git+https://github.com/wlad031/common-python.git@v0.9.0"
```

## XDG app config and TUI keys

`common_python.config` loads `config.yml`, `config.yaml`, or `config.toml` from
`$XDG_CONFIG_HOME/<app>/` (default: `~/.config/<app>/`). YAML support needs
`common-python[config]`; TOML uses stdlib `tomllib`.

```yaml
# ~/.config/my-tui/config.yml
keys:
  refresh: ctrl+r
  quit: q
```

Use `load_config_file(path, defaults=...)` for explicit CLI config paths such
as `--config`, or `load_config_files(paths, defaults=...)` for ordered system,
user, profile, and explicit-override layers. Use `load_dotenv()` for simple,
non-shell-evaluated `.env` files.

For `CommonApp` subclasses, set `CONFIG_APP_NAME` and give each configurable
`Binding` a stable `id`. Config `keys` maps binding IDs to replacement keys.

```python
class MyApp(CommonApp):
    CONFIG_APP_NAME = "my-tui"
    BINDINGS = [Binding("r", "refresh", "Refresh", id="refresh")]
```

## Modules

- `common_python.config` — XDG YAML/TOML config loading and keybinding maps
- `common_python.env` — strict environment parsing
- `common_python.http` — stdlib JSON HTTP requests and errors
- `common_python.telegram` — synchronous Telegram Bot API calls, messages and rate limits
- `common_python.ttrss` — TT-RSS API login, calls and session renewal
- `common_python.prometheus` — label rendering and stdlib exporter handler
- `common_python.web` — optional Flask health, request logging, API-key auth
- `common_python.lua` — optional Python/Lua table conversion
- `common_python.textual` — optional Textual shell and dialogs

## API clients

`Telegram(token).call(method, **payload)` performs Bot API calls. `send()`
accepts optional inline-keyboard rows and Telegram message entities; `send_photo()`
sends a photo by URL or file ID with an optional caption and keyboard; `answer()`
acknowledges callback queries. The client handles Telegram rate limits and
keeps the token-bearing URL out of raised `TelegramError` messages. It does not
implement user authorization or persistent delivery state.

`TTRSSClient(base_url, username, password).call(operation, **params)` logs in
on demand and retries once when the session has expired. `get_feeds_page()`
and `get_headlines_page()` accept caller-selected categories, paging and API
options. `iter_feeds()` iterates distinct feed pages and detects stalled
pagination. `get_article()` retrieves TT-RSS content, and `mark_read()` updates
its status. Consumers choose reconciliation and delivery policies; TT-RSS
pagination does not guarantee a consistent snapshot during concurrent changes.
These synchronous clients are intended for one thread at a time.

## Development

```bash
uv sync --extra flask --extra textual
uv run python -m unittest discover -s tests
uv run ruff check .
```

## License

MIT. See [LICENSE](LICENSE).
