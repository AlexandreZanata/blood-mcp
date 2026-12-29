# Security Policy

## Threat model & guarantees

- **100% offline:** `blood-mcp` declares `caps: [.Clock, .Env, .Fs, .Process, .Stdio]` in `package.blood` — it does not request or use `.Net`.
- **No path traversal on bundled docs/examples:** `blood_examples` and `resources/read` reject absolute paths, backslashes, `.`, and `..` segments via `is_safe_leaf`.
- **Parameterized SQL:** all queries against `bsqlite` use bound `?` parameters and escape SQL `LIKE` wildcards (`\`, `%`, `_`) with `ESCAPE '\'`.
- **Atomic cache rebuilds:** SQLite index rebuilds write to a temporary file and atomically rename into place.
- **Scoped subprocess execution:** `blood_check`, `blood_lint`, `blood_test`, `blood_verify`, `blood_project_map`, and optional `blood_get_symbol` invoke only the resolved `blood` executable inside the caller-supplied `project_dir` with explicit timeouts.

## Reporting a vulnerability

Please open a private security advisory on GitHub (`Security` → `Report a vulnerability` at `https://github.com/AlexandreZanata/blood-mcp/security/advisories/new`) or avoid posting sensitive details in public issues until a fix is available.
