# tool/

Personal local dev convenience scripts for this workspace. Not part of the
pnpm workspace (no `package.json` here), not a `scripts/` repo gate, and not
covered by any CI check — see [`scripts/AGENTS.md`](../scripts/AGENTS.md) for
what actually gates the repo.

- `dev-web.bat` — build the workspace, free port 3080 if a stale `dsh web`
  process is still holding it, then run `pnpm dsh web`. Use after changing
  source.
- `restart-web.bat` — free port 3080 and run `pnpm dsh web` without
  rebuilding. Use for a quick restart when `lib/` is already current (e.g.
  the server hung or crashed, but nothing changed since the last build).
- `kill-port.ps1` — stop whatever process is `LISTEN`ing on a given local TCP
  port (`-Port <n>`, defaults to 3080). Used by both `.bat` files above; safe
  to run standalone.

Both `.bat` files set `DSH_HOME=<repo>\.dshhome` before booting, so the
harness's runtime data (sessions, settings, credentials, profiles) lives at
[`../.dshhome/`](../.dshhome/) instead of the OS default
(`%USERPROFILE%\.dsh`). `.dshhome/` is gitignored. `DSH_HOME` cannot be set
through `.env` — `loadLayeredEnv` rejects any `DSH_*` variable there — so it
must come from an inherited environment variable, which is exactly what these
`.bat` files provide. Launching `pnpm dsh web` directly (bypassing `tool/`)
falls back to the OS default home and will not see this data.

`playline` lives under
[`.agents/skills/playline`](../.agents/skills/playline) (`project-agents`).
Start it from this harness: open the already running DSH Web, select the
workspace, then use `/playline` in that session. `/playline` runs host prep
itself. Game knowledge, templates, and profiles live in the workspace content
pack `packs/<type>/`, not in this repo. Requirements stay in `req/`. Workspace
artifacts stay in `run/` and `xcodeDev/`. `.dshhome/skills` junctions to the
playline skill dirs. Do not copy workspace `xcodeDev`, `run`, `req`, or `packs`
into git.

`profiles/node_modules` under `.dshhome` is a healed symlink farm dsh
recreates on every launch — never copy or hand-edit it. Copying it with a
tool that dereferences symlinks (e.g. plain `Copy-Item -Recurse` on Windows)
turns its cyclic workspace-package symlinks into a real, effectively
unbounded directory tree that ordinary delete tools cannot clean up; if that
ever happens, abandon the poisoned folder under a new name instead of trying
to delete it in place.
