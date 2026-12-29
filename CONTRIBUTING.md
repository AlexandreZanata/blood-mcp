# Contributing to `blood-mcp`

Thank you for helping improve `blood-mcp`!

## Requirements

- Blood compiler (`0.0.25+`)
- Clang 16+ (or `BLOOD_CC=/path/to/clang`)
- Python 3.10+ (for `scripts/validate_product.py`)

## Core invariants

1. **Zero network capability:** `package.blood` must keep `caps: [.Clock, .Env, .Fs, .Process, .Stdio]` (no `.Net`).
2. **Zero lint findings:** `blood lint` must pass with 0 errors, 0 warnings, and 0 advice.
3. **Version-keyed local cache:** index schemas that change must update the required `meta` key so older caches auto-rebuild cleanly.
4. **Safe inputs:** all SQL uses bound `?` parameters with `escape_like_literal` + `ESCAPE '\'`, and all filesystem reads validate segments with `is_safe_leaf`.

## Verification commands

```sh
blood pkg update   # only if your installed Blood differs from package.lock
blood check
blood test
blood lint
blood build --release -o ./blood-mcp
./blood-mcp doctor
python3 scripts/validate_product.py ./blood-mcp
```

All pull requests run the full Ubuntu CI suite including `validate_product.py` on the latest Blood release.
