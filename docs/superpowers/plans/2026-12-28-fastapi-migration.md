# FastAPI Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps
> use checkbox (`- [ ]`) syntax for tracking.

**Goal:** All 280 API routes are served by FastAPI instead of Flask, and
the frontend cannot tell the difference. Flask and its extensions are
removed at the end.

**Architecture:** Strangler migration behind one new entrypoint,
`asgi:app`. A small dispatcher sends each request either to a FastAPI
app, which owns the routes already ported, or to the unchanged Flask app
(wrapped with `a2wsgi`). Modules move one per commit. A ported handler
keeps its Flask twin until Task 38: a parity test compares both answers
on every test run, and until that task `wsgi:app` still serves the
whole API. Production is deployed once, when everything is done.

**Tech Stack:** Python 3.12, FastAPI >= 0.170.0, Starlette, a2wsgi,
PyJWT, SQLAlchemy 2.0, marshmallow, gunicorn 26 with its `asgi` worker,
pytest (backend `~/src/suomisf`); React/TS, Vitest, Playwright (frontend
`~/src/suomisf-ui`).

**Status:** Written 2026-12-28. In progress since 2026-12-29 on the
branch `feature/fastapi` (D12); the checkboxes show how far. The
code sketches were not run: FastAPI is not installed, and installing
it needs the intake scan of Task 7 first. The numbers under "Where
we start" were measured on `master` on 2026-12-28. The owner's
answers (the production unit, one deploy, the removals, the branch)
are worked in, and so is the review the owner forwarded: "Review of
2026-12-28" near the end says where each point went. The decisions
listed as defaults hold until the owner says otherwise.

## Task map

| Phase | Tasks | What changes | Commits |
|---|---|---|---|
| 0 Prepare | 1-6 | tests and small refactors, on Flask | 6 |
| 1 Host | 7-14 | new entrypoint, every route still Flask | 7-8 |
| 2 Port | 15-37 | one module per commit | 23 |
| 3 Retire | 38-43 | Flask removed | 6 |
| Deploy | after 43 | production, once (decision D4) | - |
| 4 Typed API | outline | separate plan (decision D5) | - |

Frontend commits: Task 13 (E2E launcher), Task 14 (optional), Task 43
(docs and the FAQ text). Nothing in `src/` has to change for the
migration itself.

Timing: Phase 0 needed no new package. Task 7 takes the newest
FastAPI at once and waits only for the owner's intake scan (D13).

## Decisions

Decided by the owner (2026-12-28):

- **D1 Production start command.** A systemd unit runs
  `gunicorn --workers 5 --bind unix:suomisf.sock -m 007 --log-level
  info wsgi:app` in `/home/mep/suomisf` as user `mep`, group
  `www-data`: five sync workers behind a unix socket, no `--timeout`
  (so gunicorn's 30 s), no pid file. The unit after the migration is
  under "Deploy and rollback".
- **D4 One production deploy**, when every task is done and passes its
  tests. Until then production runs the Flask release untouched.
- **D7 Removals.** Besides what the migration makes dead (`Procfile`,
  `suomisf.py`, `suomisf.ini`, `.flaskenv`), Task 41 removes Alembic
  (`alembic/`, `alembic.ini`), the unused `app/config.py`, the two
  MySQL drivers and `old_stuff/` (98 tracked files, 11 MB; "old_stuff
  is not used", confirmed by the owner on 2026-12-29).
- **D12 Branch.** "Create a branch for this change and do all work
  there until finished" (2026-12-29). The branch is `feature/fastapi`
  in each repo the work touches, in the main clone, without
  worktrees. `master` stays free for fixes and releases and gets the
  migration in one merge, when every task is done.

Defaults in use; say if one is wrong:

- **D2 Server.** gunicorn's own `asgi` worker. It is already installed
  (gunicorn 26.1.0), needs no new server package and keeps the
  arbiter, the socket handling and `kill -HUP`
  ([gunicorn ASGI worker][gu-asgi], [signals][gu-sig]). Fallback if
  Task 12 finds a problem: Uvicorn with the `uvicorn-worker` package
  ([Uvicorn deployment][uv-deploy]), two more packages to scan.
- **D3 Cookies.** Flask sets `access_token_cookie` and
  `csrf_access_token` on every authenticated answer (`refresh_jwts` in
  `app/impl_users.py`). Nothing reads them: the backend takes tokens
  only from the `Authorization` header and the frontend sends no
  credentials. FastAPI does not set them.
- **D5 Scope.** This plan ends when Flask is gone and production runs
  FastAPI. Typed request and response models and OpenAPI (Phase 4)
  get their own plan; an outline is at the end.
- **D6 Other work meanwhile.** Features and fixes continue on
  `master`. The branch takes them in by merging `master`: "Keeping up
  with `master`" in Global Constraints.
- **D8 Requests in flight.** Production keeps its 5 workers; each
  takes up to 2 requests at a time (`SUOMISF_MAX_CONCURRENCY`, default
  2): at most 10 in flight, today 5. With 1, a request could wait
  behind a slow one while other workers sit idle, because an `asgi`
  worker goes on accepting connections while its handlers are busy; a
  sync worker does not. Task 12 tests this; the deploy checks the
  database's connection limit.
- **D9 Long requests.** Today gunicorn kills a sync worker whose
  request runs over 30 s. It does not kill an `asgi` worker for that:
  the worker reports to the arbiter from its event loop while the
  handler runs in a thread. A watchdog keeps today's rule
  (`SUOMISF_REQUEST_TIMEOUT`, default 30 s, 0 turns it off): the
  worker logs the request and is replaced.

From the review the owner forwarded (2026-12-28); say if one is not
wanted:

- **D10 Scans.** `/security-pipeline build .` runs before each push,
  not before each commit: only the owner can start it, and the plan
  has 43 commits. This departs from the letter of
  `~/.claude/CLAUDE.md` ("Before a commit or PR"). The intake scan
  before installing (Task 7) and the ship scan before the deploy stay.
- **D11 Lint.** `ruff check .` reports 638 findings on `master`. The
  gate is "no new ones", not "none" (G3).
- **D13 Timing.** No waiting period: Task 7 takes the newest FastAPI
  at once (the owner, 2026-12-29). Until then this plan let 0.170.0,
  which came out on 2026-12-28 ([release notes][fa-head]), age a
  week first, to about 2027-01-04, as the review proposed. The
  intake scan before installing stays (D10).

## Where we start (measured 2026-12-28)

- **Routes:** 280 in 26 `app/api*.py` modules, plus Flask's static
  route. 181 are GET-only, 99 take POST/PUT/DELETE, 20 rules accept two
  methods. One rule ends with a slash (`/api/roles/`).
- **Auth:** 157 public (6 of them writes), 90 admin, 13 login, 1 refresh
  token, 10 owner-style (5 self, 3 edition owner, 2 price author), 8
  optional, and 1 that checks inside the handler
  (`/api/editions/<int:editionid>/shorts`: GET is public, PUT verifies
  the token and wants an admin). Decorators in `app/api_jwt.py` on
  Flask-JWT-Extended 4.7.4.
- **Tokens:** `Authorization: Bearer` only, HS256, access 900 s,
  refresh 30 days. Claims: `csrf`, `exp`, `fresh`, `iat`, `jti`, `nbf`,
  `sub` (a string), `type`, `is_administrator`, `name`, `role`.
- **Path parameters:** 53 `<int:>` on 51 routes, 3 `<string:>`, 111
  untyped.
- **Request use:** `request.args` 101 times (60 with `type=`),
  `request.method` 43, `request.data` 38, `get_json`/`json` 31, `files`
  3, `form` 3, `headers` 4, `remote_addr` 2, `content_length` 1. Nothing
  else of `flask.request` is used.
- **Answers:** `make_api_response` / `make_api_error` almost everywhere:
  `json.dumps` text, `application/json`, errors as `{"msg": ...}`. The
  403s and some `impl_users` answers are `json.dumps` text sent as
  `text/html`.
- **Database:** `new_session()` (about 290 call sites) makes a
  `NullPool` engine per call and registers the session in `flask.g`; a
  teardown closes them. `app/orm_decl.py` runs `create_all` at import,
  so importing the app connects to the database.
- **Tests:** 1,400 test functions in 90 files, 44 snapshot files. 265
  of 280 routes are reached; line coverage 77.8 % (report of
  2026-12-22), floor 67. The suite uses Flask's test client; 36
  `app.app_context()` blocks and two tests import
  `flask_jwt_extended`.
- **Frontend:** axios, cross-origin in every environment. It reads
  status codes and `data.msg`; a 401 whose `msg` contains
  `Token has expired` starts a token refresh. 86 Playwright spec files,
  69 Vitest files. The E2E setup starts `gunicorn wsgi:app --workers 16`
  on port 5001.
- **Production:** nginx in front of the unit of D1. So today: at most
  5 requests in flight; a worker is killed when its request runs over
  30 s; the app sees no client address (unix socket) and takes it
  from nginx's `X-Real-IP`. nginx limits uploads to 1 MB
  (`suomisf-ui/docs/ui-redesign/pages/feedback.md`, checked
  2026-11-30). The server has 2 GB of memory
  (`docs/similarity-timer.md`).
- **Jobs on the workstation:** systemd user timers run
  `scripts/adaptations_job.sh` daily and the similarity scripts hourly
  from this checkout and its `.venv`, against production through a
  tunnel. They run whatever the clone has checked out, so the branch
  from 2026-12-29. Seven scripts import the `app` package, the
  adaptations job
  among them: what Tasks 40 and 41 do to the checkout reaches the
  jobs the same day, not at the deploy.
- **Code that others import from route modules:** `search_with_fts`
  (263 lines in `app/api.py`; `app/impl_searchhits.py` and
  `tests/api/test_searchhits.py` import it) and the address lookup in
  `app/api_pageview.py` (`tests/api/test_pageview.py` stubs it there).
  `tests/api/test_route_auth.py` parses `app/api*.py`. Nothing else
  outside `app/__init__.py` imports a route module.
- **Lint:** `ruff check .` reports 638 findings: 597 E501 (long
  lines), 23 E741, 7 C408, 4 B905, 3 C416, 2 E731, 1 B023, 1 C420.
  The 26 route modules have 11, all E501. pyright has a config in
  `pyproject.toml` but no command in `.venv`: no type check runs.
- **Network in tests:** a `network` marker exists and
  `pdm run test-cov` leaves those tests out (two, in
  `tests/test_adaptation_sources.py`); plain `pytest` runs them.
  Nothing stops an unmarked test from reaching a website. Modules
  that can: `adaptation_sources`, `api_pageview` (`ip-api.com`),
  `discord`, `impl_award_import`, `impl_email`, `impl_kirjasampo`,
  `impl_kirjasampo_check`, `impl_pricing`, `impl_wikimedia`, `isbn`.

## How the two stacks live together

```
gunicorn asgi:app --worker-class asgi
└─ NormalizePath         //static/x -> /static/x,
   │                     /api/roles -> /api/roles/
   └─ ConcurrencyLimit   at most N requests in flight per process;
      │                  watchdog for a request over the time limit
      └─ Dispatcher
         ├─ path owned ─> CORSMiddleware(FastAPI app)
         │                 RequestContextMiddleware, routers,
         │                 StaticFiles at /static, error handlers
         └─ any other ──> a2wsgi WSGIMiddleware(Flask app)
                           unchanged, with its own Flask-Cors
```

- A path is **owned** when it starts with `/static/` or matches the path
  pattern of a FastAPI route, whatever the method. So a ported path with
  a wrong method answers 405 from FastAPI, and a path moves with all its
  methods at once.
- That decides the order of the ports. A ported pattern takes every
  request it matches, also one that Flask gives to a more specific
  rule of a module not ported yet. With works ported,
  `/api/work/{workid}/tags/{tagid}` (PUT, DELETE) matches
  `POST /api/work/1/tags/import`, a Kirjasampo route, and FastAPI
  answers 405. So Kirjasampo goes before works (Tasks 31, 32), and
  `test_ported_patterns_take_no_unported_request` (Task 11) checks
  every step. A run of all 23 steps against Werkzeug's own matcher
  (4,932 sample requests) finds no other case in this order.
- Each stack keeps its own CORS layer; they never see the same request.
  `CORSMiddleware` wraps the FastAPI app from outside, so 500 answers
  carry CORS headers too.
- `new_session()` works in both: it registers the session with the
  FastAPI request if there is one, otherwise in `flask.g` as now.
- `wsgi:app` serves the whole API until Task 38 deletes the Flask
  route modules. After that it starts but answers 404 to everything;
  Task 40 deletes it. Until Task 38, taking a router out of
  `ROUTERS` gives its routes back to Flask.
- The Kirjasampo watcher is started by the FastAPI app's lifespan
  (Task 8), once per worker; `wsgi.py` goes on starting it for
  `wsgi:app`. Importing `asgi` starts no thread.

New files (all created by the tasks below):

```
asgi.py                       entrypoint: app = create_asgi_app()
app/request_context.py        ContextVar: sessions, verified token
app/auth_tokens.py            encode/decode tokens with PyJWT
app/identity.py               current user id, either stack
app/web/main.py               builds the tree above
app/web/dispatch.py           Dispatcher
app/web/middleware.py         NormalizePath, ConcurrencyLimit,
                              RequestContextMiddleware
app/web/errors.py             error handlers -> {"msg": ...}
app/web/responses.py          make_api_response & co., same bytes
app/web/compat.py             CompatRequest: flask.request look-alike
app/web/auth.py               the app/api_jwt.py names as dependencies
app/web/routers/<module>.py   one APIRouter per ported module
app/impl_pageview.py          address lookup, user-agent parsing
tests/support/                routes, http_client, parity, tokens,
                              netguard, stubs, lint, slow_app
tests/fixtures/contract/      routes.json (the frozen inventory),
                              ruff_baseline.json
```

## Global Constraints

- **Frozen interface.** Paths, methods, status codes and answer bodies
  do not change. Handler-made bodies stay byte for byte (`json.dumps`
  defaults). Errors stay `{"msg": ...}`. Token secret, algorithm,
  claims and lifetimes stay; tokens made by either stack are accepted
  by the other.
- **No API change rides along.** A bug found on the way goes to "Found
  on the way" at the end of this file and is fixed in its own commit.
- **One editable copy.** On the branch a ported route lives in
  `app/web/routers/` and its Flask twin is frozen. Work on `master`
  knows only the Flask modules and goes on editing them.
- **Keeping up with `master` (D6).** Before a task starts, if
  `master` has moved, merge it into the branch (a merge, not a
  rebase: commits keep their hashes) and run G3. What the merge needs
  goes into its own commit:
  - A change to a Flask file that already has its FastAPI copy is
    repeated in the copy. `test_frozen_flask_files_are_unchanged`
    (Task 8) fails until the hash is recorded again: it knows every
    ported route module, `app/api_helpers.py` and `app/api_jwt.py`
    as they were when they were copied.
  - A new route goes into `routes.json` (`route_inventory.py
    --write`; the diff shows only that route). If its module is
    ported it is copied into the router too; if a ported pattern
    matches its path, its module is ported next.
  - A ruff finding that came with the merge is fixed in that same
    follow-up commit. The baseline does not grow, and
    `lint_baseline.py --write` refuses when a count has risen.

  Nothing of the migration reaches `master` before the final merge.
- **Handlers stay as they are.** Sync `def`, bodies copied verbatim, no
  `async def` endpoints, no Pydantic models or `response_model` before
  Phase 4. A handler returns a `Response` from `app/web/responses.py`,
  never a dict, string or tuple.
- **Code the plan adds.** Type hints on every function signature
  (`test_new_code_is_annotated`, Task 1). Logic belongs to the impl
  layer, and nothing outside `app/__init__.py` imports a route module
  (`test_only_the_app_imports_route_modules`, Task 6). An unhandled
  exception answers 500 with a fixed text; the exception goes to the
  log only. Comments say why, not what.
- **Tests.** Never against the main database. One pytest session at a
  time, and never while Playwright runs: both use `suomisf_test`. No
  golden refresh and no snapshot update during this plan: a changed
  snapshot is a regression. An existing assertion is not edited to make
  a port pass; stop and ask instead.
- **No network in tests.** From Task 3 a test that reaches anything
  but this machine fails, unless it is marked `network`; pytest leaves
  those out by default. Outbound calls are stubbed in the impl
  module. A server that a test starts is outside the guard, so such
  a test calls only routes that stay inside the database.
- **Scans.** Only the owner can start them: before installing a
  package, `/security-pipeline intake <path>` (Task 7); before each
  push, `/security-pipeline build .` (D10, gate G7); before the
  production deploy, `/security-pipeline ship .`. A finding is fixed
  only when the owner has approved the fix.
- **Secrets.** They stay in `.env`; none is hardcoded, logged or
  printed. A check on settings prints names, never values.
- **Repo rules.** Backend lines <= 79 characters. Work on the branch
  `feature/fastapi`, in the main clone, no worktree (D12); the
  frontend gets its branch of the same name in Task 13. Stage by
  path (`git add <paths>`, never `-A`): the owner's own uncommitted
  work stays out of these commits. Nothing is pushed, and nothing is
  merged into `master`, without the owner's yes. No schema change
  and no SQL migration in this plan.
- **Documentation.** New or changed tests go into
  `tests/TEST_DOCUMENTATION.md`; `tests/API_COVERAGE.md` is regenerated,
  not edited. The wiki describes behaviour, which does not change:
  every task's summary says "wiki: nothing needed", except Task 43.
- **Production.** No task touches the server: no restart, no unit
  change, no package change there before "Deploy and rollback" (D4).
  At the deploy: backend first; the frontend build does not depend on
  which stack answers.

## Accepted differences

These are deliberate. Nothing the frontend reads changes.

1. Error pages the framework itself makes (unknown path 404, wrong
   method 405, 415/400 from JSON parsing, unhandled 500): Flask sends
   HTML, FastAPI sends `{"msg": "<reason>"}`. Same status codes.
2. No `Set-Cookie` on authenticated answers (D3), and no `Vary: Cookie`.
3. CORS: `Access-Control-Allow-Origin: *` instead of echoing the origin;
   preflights are answered by Starlette. Equal for a client that sends
   no credentials.
4. A plain `OPTIONS` without preflight headers: 200 with `Allow` in
   Flask, 405 in FastAPI. Browsers only send preflights.
5. `/api//x` and `/api/roles` are answered directly instead of with a
   308 redirect to the clean path.
6. JSON bodies that Flask labelled `text/html` are labelled
   `application/json`. Same bytes.
7. Token-error and login/refresh bodies are the same JSON; whitespace
   and key order may differ (Flask's `jsonify` pretty-prints in debug).
8. `HEAD` on a GET route keeps working: FastAPI adds it since 0.170.0
   ([release notes][fa-head]); hence the version floor.
9. Digits of other scripts in an `int` parameter: Werkzeug's `\d+`
   reads `/api/works/١٢٣` as work 123, Starlette's `[0-9]+` answers
   404 ([source][st-cv]). The frontend sends ASCII digits only.
   Found in Task 1.

## Review Focus

1. Tokens work across the stacks in both directions, including after
   Task 37 moves login.
2. Every 401 body has a string `msg`. The frontend's interceptor reads
   `data['msg'].includes(...)` and throws on anything else.
3. Sessions are closed after every FastAPI request, also when the
   handler raises. PostgreSQL connections return to the idle count.
4. Route order, in two places. Inside FastAPI, Starlette takes the
   first match ([path order][fa-path]); Flask sorts by specificity.
   Known pairs: `/api/issues/sizes`, `/api/tags/types`,
   `/api/tags/similar` against their `<id>` rules, and
   `/api/people/<int:person_id>/awarded` (awards) against
   `/api/people/<person_id>/awarded` (people). Between the stacks,
   the dispatcher gives FastAPI every path a ported pattern matches:
   Kirjasampo's `/api/work/<int:work_id>/tags/import` against works'
   `/api/work/<workid>/tags/<tagid>`, and the two handlers of
   `/api/person/<personid>/images` (GET in wikimedia, POST in
   people). Task 11 has a test for each place.
5. Path parameter types. Flask passes a string for an untyped
   parameter even where the function says `int`
   (`api_deleteissueimage(issueid: int, ...)`). FastAPI would convert
   and validate. Routers annotate such parameters `str`.
6. Query arguments with `type=int`: text gives the default, not an
   error (60 places, most in stats).
7. Uploads: the `file` part, the `entry_id` form field, the 413 check
   by `Content-Length`, a missing file.
8. More than one request per process at a time, in threads: the
   module-level `_image_cache` and `_ua_parse`, `asyncio.run()` in two
   handlers, and the number of database connections.
9. `//static/` URLs in dev and E2E (`VITE_IMAGE_URL` ends with `/` and
   `image_src` starts with one). Production nginx serves `/static/`.
10. The Kirjasampo watcher: one per worker, started by the lifespan
    ([lifespan events][fa-life]) from Task 8 on, none in tests or
    scripts. `start_watcher()` logs nothing; the lifespan writes the
    line that the server tests count.
11. Requests longer than gunicorn's `--timeout`. A sync worker is
    killed at 30 s. An `asgi` worker is not: for workers other than
    sync the timeout "is not tied to the length of time required to
    handle a single request" ([gunicorn settings][gu-set]); it
    reports to the arbiter from its event loop once a second,
    whatever a handler thread does (`gunicorn/workers/gasgi.py`,
    26.1.0). The watchdog of Task 8 keeps the 30 s rule (D9); Task 12
    tests it on a real server.
12. Requests in flight. `--worker-connections` "only affects the
    gthread and gevent worker types" ([gunicorn settings][gu-set]):
    in 26.1.0 the `asgi` worker stores it and never compares, and it
    accepts connections while its handlers are busy.
    `ConcurrencyLimit` is the only bound (D8).
13. The unix socket of production: no client address in the ASGI
    scope (`request.client` is `None`), the socket's mode from
    `-m 007`, and nginx as the client: before version 1.29.7 it
    speaks HTTP/1.0 to a backend by default, since then 1.1
    ([nginx proxy module][ng-proxy]). Task 12 tests all of it.
14. Memory: five workers on a 2 GB server. Task 12 measures
    `wsgi:app` and `asgi:app` back to back; the finished code is
    measured again before the deploy.
15. No test reaches a website. The guard of Task 3 covers the pytest
    process only: a server that a test starts is a process of its
    own. The parity probes skip the routes on `NETWORK_ROUTES`;
    those get cases with the fetch stubbed.
16. Tests that pass with nothing to check. `test_route_auth.py`
    parses `app/api*.py`; before Task 38 deletes those files it must
    read the routers, and it asserts that it saw as many routes as
    the inventory has.

## The gate every task passes

Commands run in `~/src/suomisf` unless marked. From Task 3 pytest
leaves the tests marked `network` out by itself; before that, add
`-m 'not network'` to G1.

- **G1 Fast loop:** the task's own test files, e.g.
  `pdm run pytest tests/api/test_tags.py -x`.
- **G2 Contract:** `pdm run pytest tests/api/test_route_inventory.py
  tests/api/test_http_contract.py tests/api/test_port_parity.py
  tests/api/test_auth.py tests/api/test_route_auth.py
  tests/test_router_rules.py tests/test_code_rules.py` (those that
  exist by then).
- **G3 Full:** `pdm run test-cov` (every test, coverage floor), then
  `pdm run python tests/scripts/endpoint_coverage.py`. No snapshot
  file may differ. Lint is part of the test run
  (`test_no_new_ruff_findings`, Task 1): no file has more findings of
  a rule than the baseline records, and a file the baseline does not
  know has none (D11).
- **G4 E2E** (in `~/src/suomisf-ui`, on its branch from Task 13 on,
  and after G3 has finished): the specs
  the task names, then `npx playwright test --project=chromium`. At the
  end of a phase: `npm run test:e2e` and
  `npm run test:e2e:password-reset`. From Task 13 on, E2E runs the
  backend through `asgi:app`; before that G4 applies only where a task
  says so.
- **G5 Docs:** `tests/TEST_DOCUMENTATION.md`, the regenerated
  `tests/API_COVERAGE.md`, this file's checkboxes. From Task 11 on
  also `python generate_api_docs.py` when route files changed; until
  then its two output files are left as they are ("Found on the
  way").
- **G6 Commit:** stage the task's files by path, then one commit with
  the message the task gives. No scan here (D10). Reload the dev
  backend (`kill -HUP $(cat /tmp/gunicorn.pid)`) and `curl` one route
  the task touched on port 5000.
- **G7 Push:** commits stay local until the owner says push, and it
  is the branch that is pushed. Before a push the owner types
  `/security-pipeline build .` in the repo to be pushed; what it
  finds is fixed only as the owner approves. Suggested: at the end
  of each phase. Neither repo deploys on push.

The spec lists under G4 are chosen by file name. The full chromium run
is what counts.

---

## Phase 0: Prepare, still on Flask

No new package, no behaviour change. Every new test passes on Flask
first: these tests define what "the same" means later.

### Task 1: Route inventory and baseline

**Files:**
- Create: `tests/support/__init__.py`, `tests/support/routes.py`
- Create: `tests/scripts/route_inventory.py` (`--write` regenerates)
- Create: `tests/fixtures/contract/routes.json`
- Create: `tests/api/test_route_inventory.py`,
  `tests/test_route_support.py`
- Create: `tests/support/lint.py`, `tests/scripts/lint_baseline.py`
  (`--write` regenerates), `tests/fixtures/contract/ruff_baseline.json`,
  `tests/test_lint_baseline.py`
- Create: `tests/test_code_rules.py`
- Modify: `tests/api/test_auth.py`

**Interfaces:**
- `served_routes() -> list[RouteInfo]`; `RouteInfo` is a dataclass
  with `methods`, `path`, `auth`, `module`, `view`. Paths in one
  neutral form: `<int:x>` becomes `{x:int}`, `<x>` and `<string:x>`
  become `{x}`. `methods` holds what the route declares: the `HEAD`
  and `OPTIONS` that a framework adds by itself are left out, and so
  is the static route.
- `auth` is one of `public`, `optional`, `login`, `refresh`, `admin`,
  `self`, `owner`, `author`, `inline`: read from the decorators, and
  from `optional_user_id()` (`optional`) or `verify_jwt_in_request()`
  (`inline`: the handler decides, possibly per method) in the body.
- `frozen_routes()` reads `routes.json`. `fill_path(path, values)`
  puts values in place of the parameters (1 by default),
  `parameters(path)` lists them, and `routes_matching(path, routes)`
  tells which patterns a request path fits.
- `tests/support/lint.py`: `ruff_counts()` runs `ruff check
  --output-format json` and returns the number of findings per file
  and rule; `new_findings(baseline, now)` lists every file and rule
  whose count rose, and every finding in a file the baseline does
  not have. Counts, not line numbers: moving code does not trip it.

- [x] **Step 1: Baseline.** Run `pdm run test-cov`, `pdm run ruff
  check . --statistics` and, in suomisf-ui, `npm run test:e2e`. Write
  pass counts, coverage, the ruff total and E2E wall time into the
  table at the end of this task. While E2E runs, sample
  `select count(*) from pg_stat_activity where datname =
  'suomisf_test'` once a second and note the peak.
- [x] **Step 2: Write the inventory tools and generate
  `routes.json`.** Expect 280 entries and the auth counts under "Where
  we start"; look into any difference before going on. (Both as
  expected; the file also equals what the decorators in the source
  declare.) `tests/test_route_support.py` tests the reading itself
  on hand-made paths and handlers: `test_neutral_path`,
  `test_neutral_path_refuses_an_unknown_converter`,
  `test_parameters_and_fill_path`,
  `test_routes_matching_reads_int_and_text_parameters`,
  `test_auth_kind` (15 handlers),
  `test_auth_kind_refuses_what_it_cannot_read` (an unknown decorator
  or argument stops the inventory instead of passing for public),
  `test_method_paths_and_auth_counts`,
  `test_dump_routes_is_sorted_json_with_short_lines`.
- [x] **Step 3: Lint baseline.** Write `tests/support/lint.py` and
  generate `ruff_baseline.json`. Expect 638 findings and the rule
  counts under "Where we start". Tests in
  `tests/test_lint_baseline.py`:
  - `test_no_new_ruff_findings`: the tree against the baseline.
  - `test_ruff_counts_reads_findings_per_file_and_rule`: a temporary
    tree with two unused imports in one file.
  - `test_a_higher_count_is_reported`, `test_a_lower_count_passes`,
    `test_a_finding_in_an_unknown_file_is_reported`,
    `test_a_rule_new_to_a_known_file_is_reported`: `new_findings()`
    on small hand-made counts.

  The baseline only shrinks. Regenerate it when findings were fixed
  or files deleted, never to let a new finding in: `--write` refuses
  when a count has risen.
- [x] **Step 4: Tests** in `tests/api/test_route_inventory.py`:
  - `test_served_routes_match_inventory`: served (method, path) pairs
    equal the frozen ones; none missing, none extra.
  - `test_auth_kinds_match_inventory`: no route changed its auth kind.
  - `test_admin_route_with_user_token_is_403` (every method of the 90
    admin routes, 107 cases): Test User's token gets 403 and
    `Toiminto vaatii ylläpitäjän oikeudet`.
  - `test_int_parameter_rejects_text`: `abc` in place of each of the
    53 `int` parameters in turn. The 51 paths that then fit no route
    get 404.
  - `test_text_in_int_parameter_can_fit_another_route`: the other two
    fit the pattern of another route, which answers.
    `GET /api/people/abc/awarded` gets 400 from the awards route of
    `api_people` (it takes any text), and
    `POST /api/work/abc/tags/import` gets 405 from the route of one
    tag of a work. No third such path exists.
- [x] **Step 5:** `test_write_route_without_token_is_401` in
  `tests/api/test_auth.py` takes its cases from `frozen_routes()`
  instead of `flask_app.url_map`. The number of cases stays the same
  (108, the same list).
- [x] **Step 6:** `tests/test_code_rules.py` with
  `test_new_code_is_annotated`: by parsing, every function in the
  code this plan adds has a type hint on each parameter and on its
  return value. The test lists the places in `NEW_CODE`:
  `tests/support/` and the new scripts now; `app/web/`,
  `app/request_context.py`, `app/auth_tokens.py`, `app/identity.py`
  and `asgi.py` are added by the task that creates them
  (`test_listed_new_code_exists` fails for a place that is not
  there). Test files are not on the list.
  `test_missing_annotations_are_found` and
  `test_annotated_code_has_nothing_missing` test the check itself.
- [x] **Step 7:** G3 (2,051 passed, 2 skipped; coverage 78.71 %;
  266 of 280 routes reached), G5, G6. No application code
  changed, so the dev backend was not reloaded.

**Commit:** `FastAPI migration: route inventory, lint baseline, tests`

Measured 2026-12-29 on `feature/fastapi`, before any change to `app/`:

| Baseline | Value |
|---|---|
| pytest passed / skipped | 1,850 passed, 2 skipped, 12 min 0 s |
| line coverage | 80.0 % (13,623 of 17,019 lines) |
| coverage with branches (floor 67) | 78.67 % |
| E2E chromium passed, wall time | 559 passed, 3 min 36 s |
| E2E firefox passed, wall time | 559 passed, 4 min 22 s |
| peak connections to suomisf_test | 14 (one sample; else <= 10) |
| ruff findings (638 on 2026-12-28) | 638 in 22 files |

The E2E times include the setup (restore, build, servers: 37 s
each). Connections were sampled once a second, 461 times; half the
samples saw none or one.

### Task 2: HTTP contract tests

What the frontend relies on outside any one route, pinned on Flask.
They assert the contract, not Flask's incidental bytes: status codes,
`msg` texts and headers a browser needs. Where "Accepted differences"
allows two answers, the test accepts both.

**Files:**
- Create: `tests/api/test_http_contract.py`
- Create: `tests/support/rawpath.py` (send a path such as `//static/x`
  as it is; Flask's test client reads `//host/path` as a host),
  `tests/test_rawpath.py`

- [x] **Step 1: CORS**
  - `test_preflight_allows_the_frontends_headers`: `OPTIONS /api/works`
    from `http://localhost:3000` asking for `PUT` with `authorization`,
    `content-type`, `x-csrf-token` gets 200; allow-origin is `*` or
    the origin; the three headers and `PUT` are allowed.
  - `test_get_with_origin_has_allow_origin`
  - `test_error_answers_have_allow_origin`: 401, 403, 404 and 405.
- [x] **Step 2: Token errors** (`test_jwt_error_answers`, one case
  each, status and `msg`; the expired token is a real one with `exp`
  in the past, signed again with the app's key by `_signed_again()`
  in the test file until Task 5 brings `mint_token`):
  - no header: 401 `Missing Authorization Header`
  - `Basic abc`: 401 `Missing 'Bearer' type in 'Authorization'
    header. Expected 'Authorization: Bearer <JWT>'`
  - `Bearer` alone: 422 `Bad Authorization header. Expected
    'Authorization: Bearer <JWT>'`
  - `Bearer abc`: 422 `Not enough segments`
  - wrong signature: 422 `Signature verification failed`
  - expired: 401 `Token has expired`
  - refresh token on a normal route: 422
    `Only non-refresh tokens are allowed`
  - access token on `/api/refresh`: 422
    `Only refresh tokens are allowed`
  - `test_every_auth_kind_answers_401_with_msg`: one route of each
    auth kind, no token; the body has a string `msg`.
    `test_every_auth_kind_that_needs_a_token_has_a_case` keeps the
    list complete.
  - `test_forbidden_messages`: the four 403 texts of
    `app/api_jwt.py` (admin, own data, edition owner, price author).
- [x] **Step 3: Tokens**
  - `test_access_token_claims_and_lifetime`: the eleven claims, `sub`
    a string, `exp - iat == 900`, `type == 'access'`.
  - `test_refresh_token_lifetime`: 2,592,000 s.
  - `test_login_answer_keys`: `access_token`, `refresh_token`, `name`,
    `role`, `id`.
  - `test_admin_login_marks_the_token`: role `admin`, and
    `is_administrator` is true in the token.
  - `test_refresh_answers_with_new_tokens`: `POST /api/refresh` with
    the refresh token and the body the frontend sends
    (`{"username": <name>}`) gets 200 and the same five keys (the
    route has no test today).
  - `test_refresh_gives_tokens_of_the_tokens_user`: Test User's
    refresh token with `{"username": "Test Admin"}` gets Test User's
    tokens. The body's name is required but decides nothing.
  - `test_refresh_without_username_is_401`: the refresh token and
    `{}` get 401 `api_login: Virheelliset parametrit.`
- [x] **Step 4: Routing**
  - `test_unknown_path_is_404`, `test_wrong_method_is_405`
  - `test_extra_trailing_slash_is_404`: `/api/works/`
  - `test_roles_with_and_without_slash`: both end at 200 with the same
    JSON, following redirects.
  - `test_head_on_a_get_route`: 200, empty body.
  - `test_doubled_slash_in_api_path`: `/api//countries` ends at 200.
  - `test_non_ascii_path_parameter`: a filter route with `ä` in the
    pattern (`/api/filter/countries/itä`, as text and percent-encoded).
  - `test_static_segment_wins_over_parameter`: `/api/issues/sizes`,
    `/api/tags/types`, `/api/tags/similar` reach their own handlers.
  - `test_person_awards_numeric_and_text_id`: a number reaches the
    awards handler, `abc` the people one; pin both answers.
  - `test_tag_import_path_is_not_taken_by_the_tag_route`:
    `POST /api/work/1/tags/import` without a token is 401, not 405.
    Kirjasampo's route answers it; works has only `PUT` and `DELETE`
    on `/api/work/<workid>/tags/<tagid>`.
- [x] **Step 5: Static files**
  - `test_static_file_is_served`: `/static/css/suomisf.css`, bytes
    equal the file.
  - `test_static_file_with_doubled_slash`: `//static/css/suomisf.css`.
    Flask answers it with 200 and no redirect (Werkzeug drops the
    slashes a path begins with; only a doubled slash further in gets
    the 308). The test wants the same.
  - `test_static_missing_and_traversal_are_404`: through `get_raw()`,
    so that `..` reaches the application.
  - `tests/test_rawpath.py`: `test_get_raw_sends_the_path_as_written`,
    `test_a_client_reads_two_leading_slashes_as_a_host`.
- [x] **Step 6: Bodies**
  - `test_login_without_json_content_type_is_415`
  - `test_login_with_broken_json_is_400`
  - `test_json_answers_are_application_json`
- [x] **Step 7:** G3 (2,110 passed, 2 skipped; coverage 78.84 %;
  267 of 280 routes reached), G5, G6. No application code
  changed.

**Commit:** `FastAPI migration: HTTP contract tests`

### Task 3: Network guard, and tests for the routes no test reaches

The owner's rule: the default suite runs without network. Nothing
enforces it today, and the parity probes of Task 11 will call every
GET route there is. `tests/API_COVERAGE.md` lists 15 routes without a
test; several fetch from a website, which is why. `/api/refresh` got
its test in Task 2. The other 14 get theirs here, with the fetch
stubbed.

**Files:**
- Create: `tests/support/netguard.py`, `tests/support/stubs.py`,
  `tests/test_netguard.py`
- Modify: `tests/conftest.py` (installs the guard), `tests/pytest.ini`
  (`addopts` gains `-m "not network"`)
- Create: `tests/api/test_articles.py`, `tests/api/test_pricing_api.py`
- Modify: `tests/api/test_magazines_issues.py`,
  `tests/api/test_person_images.py`, `tests/api/test_users.py`
- Modify: `tests/api/test_scrapers.py`. Its replay of recorded pages
  moved to `tests/support/stubs.py`, so that the route tests here
  and the parity cases of Task 33 use the same one. Its tests are
  unchanged.
- Not changed after all: `tests/api/test_persons.py`. The text-id
  copy of `/api/people/<person_id>/awarded` got its test in Task 2
  (`test_person_awards_numeric_and_text_id`).

**Interfaces:**
- The guard is installed once per session and replaces
  `socket.socket.connect`, `connect_ex` and `socket.getaddrinfo`.
  Loopback addresses, `localhost` and unix sockets pass: the
  database, and the servers Task 12 starts. Anything else is
  recorded and refused with `OSError`. An autouse fixture fails the
  test during which an attempt was recorded: handlers catch
  exceptions, so refusing alone would not show. For a test marked
  `network` the guard is off.
- `SUOMISF_NETGUARD=record` records without failing and prints the
  list at the end of the run. It is for Step 2 here and for finding
  `NETWORK_ROUTES` in Task 11.
- With `-m "not network"` in `addopts`, `pytest` on any path under
  `tests/` leaves the marked tests out; `pytest -m network` runs
  them. A bare `pytest` in the repo root reads `pyproject.toml`,
  not `tests/pytest.ini`, so the guard also skips a marked test
  itself unless `-m` names the marker.
- `patch_in_route_modules(monkeypatch, module, name, value)` in
  `tests/support/stubs.py` sets `name` in `app.api_<module>` and in
  `app.web.routers.<module>`, whichever exist. It is for a name that
  a route module binds at import, such as `find_person_images`: a
  stub in the impl module would miss it, and a stub in the Flask
  module alone stops working the day the module is ported.
  Everything else is stubbed in the impl module.
- `replay_recorded_pages(monkeypatch)`, also in `stubs.py`, makes
  `requests.get` of `app.impl_pricing` and `app.impl_award_import`
  answer from `tests/fixtures/html`. A request that was not recorded
  fails the test. `recorded_index()` is the index of those pages
  (`pages`, `query`, `product_urls`).

```
GET          /api/articles/<articleid>
GET          /api/articles/<articleid>/tags
PUT, DELETE  /api/articles/<articleid>/tags/<tagid>
GET          /api/magazines/<magazineid>/publisher
GET          /api/magazines/<magazineid>/tags
GET          /api/people/<person_id>/awarded        (text id only)
GET          /api/person/<personid>/images          (Wikimedia)
GET          /api/users/<int:userid>/stats/read-genres
GET          /api/antikvaari/search
POST         /api/edition/<int:edition_id>/antikvaari/prices
GET          /api/edition/<int:edition_id>/antikvaari/prices/count
GET          /api/price-sources
POST         /api/prices/scrape-url
POST         /api/work/<int:work_id>/antikvaari/fetch
```

- [x] **Step 1: `tests/test_netguard.py`** (33 cases)
  - `test_outside_address_is_refused_and_recorded` (`192.0.2.1`, an
    address reserved for documentation)
  - `test_name_lookup_is_refused_and_recorded` (`example.invalid`)
  - `test_loopback_and_unix_sockets_pass`
  - `test_is_local` (14 names and addresses)
  - `test_an_inactive_guard_lets_everything_pass`,
    `test_unreported_hands_each_attempt_out_once`,
    `test_describe_groups_attempts_by_target`,
    `test_this_session_runs_behind_the_guard`
  - `test_recorded_attempt_fails_a_test_that_caught_the_error`
  - `test_attempt_of_a_wider_fixture_fails_its_first_test`
  - `test_network_marker_turns_the_guard_off`
  - `test_marked_tests_are_skipped_unless_asked_for`,
    `test_marker_expression_decides_about_marked_tests` (3)
  - `test_record_mode_lists_attempts_and_fails_no_test`
  - `test_addopts_leave_network_tests_out`
  - `test_patch_in_route_modules_sets_every_copy`,
    `..._with_one_copy`, `..._refuses_what_is_not_there`

  The guard as a plugin is tried in small pytest sessions of their
  own (pytest's `pytester`, a new process each). Where a call has to
  pass, a stand-in takes the place of the real lookup: these tests
  do not use the network either.
- [x] **Step 2: What reaches out today.** `SUOMISF_NETGUARD=record
  pdm run test-cov` on 2026-12-29: 2,139 passed, and the list of
  attempts is empty. No test of the suite tries to leave the
  machine, so there was nothing to stub or to mark. The two tests
  that are live on purpose carry the `network` marker already and
  were left out, as before.
- [x] **Step 3:** For each of the 14 routes one test of the normal
  answer and one of its main error answer (missing record, bad id or
  bad body). Ids come from the test database, not hard-coded. They
  are read through `new_session()`, not `db_session`: that fixture
  pushes an application context which stays for the rest of the
  session, and Flask then uses it for every request (one shared
  `g`, no teardown between requests). No test uses it; Task 5 makes
  it a plain session. A stub answers with a captured page where
  `tests/fixtures/` has one; a hand-made answer says so in its
  docstring.
  - `tests/api/test_articles.py` (13 cases): the article and its
    tags, a missing article, a text id; a tag added and removed
    again by an admin; text ids, a missing article and a tag the
    article lacks.
  - `tests/api/test_pricing_api.py` (24 cases), with the shops'
    recorded pages: search by default and by `source`, without `q`,
    with a source that cannot search; fetch of one address, without
    addresses, from a source that cannot fetch, for a missing work;
    fetched rows saved once and skipped the second time, saved by
    the edition's owner, a body that is no list, a missing edition;
    the count; the price sources; scrape-url for the five shops,
    without an address, for an unknown shop.
  - `test_magazines_issues.py`: `TestMagazineStubs` (4 cases) in
    place of the two skipped tests.
  - `test_users.py`: `TestUserStatsReadGenres` (2 cases).

  Pinned as it is today, although it looks odd: a missing article
  is 200 with `{}` and its tags 200 with `[]`; the two magazine
  stubs answer status 0 without a body, whatever the id (Task 21);
  `read-genres` of an unknown user is 200 with `[]`; the price count
  of a missing edition is `{"count": 0}`. The Antikvaari fetch asks
  for a page of each copy, and those were not recorded: fetch is
  tested with `source` Antikka, where a product page is one copy.
- [x] **Step 4:** `test_person_images_from_wikimedia`: stub
  `find_person_images` with a coroutine through
  `patch_in_route_modules`; check the answer and that `limit` is
  passed on. Two more cases: `limit` is 20 when it is not given,
  and when it is no number (the route's only error branch: logged,
  not answered).
- [x] **Step 5:** G3, with the guard refusing: 2,189 passed, none
  skipped (the two skipped stub tests are gone), the 2 `network`
  tests left out; coverage 79.82 %. "Not reached by any test" in
  `tests/API_COVERAGE.md` is now empty (280 of 280). No snapshot
  file differs.
- [x] **Step 6:** G5, G6. No application code changed, so the dev
  backend was not reloaded.

Checked by changing ten things in `app/` at once (two statuses, two
messages, the default limit, a flag, the saved user id, the count, a
filter, the chosen source) and running the new tests: every change
failed its test. With the source change a search went out unstubbed;
the guard refused it and failed that test at teardown ("refused
network use: lookup www.antikvaari.fi"). The changes were reverted.

**Commit:** `Tests: network guard; the 14 API routes no test reached`

### Task 4: Tests for untested branches of 36 views

Views whose body is under 60 % covered, mostly the bad-id and bad-body
branches. The list is from the report of 2026-12-22; the report
regenerated in Task 3 (2026-12-29) names the same 36.

**Files:**
- Create: `tests/api/test_untested_branches.py`

```
api.py         GET /api/editions/<edition_id>/work
               GET /api/filter/alias/<id>
               GET /api/filter/languages/<pattern>
               GET /api/latest/covers/<count>
api_changes    DELETE /api/changes/<changeid>
               GET /api/person/<personid>/changes
               GET /api/work/<workid>/changes
api_countries  GET /api/filter/countries/<pattern>
api_editions   GET /api/editions/<editionid>
               POST /api/editions/<editionid>/copy
api_issues     DELETE /api/issues/<issueid>
               POST, PUT /api/issues/<issueid>/contributors
api_magazines  DELETE /api/magazines/<magazineid>
api_people     DELETE /api/people/<person_id>
               GET /api/people/<person_id>/articles
               GET /api/people/<person_id>/issue-contributions
               GET /api/people/<personid>/chiefeditor
               GET /api/people/<personid>/shorts
api_publishers DELETE /api/publishers/<publisherid>
api_pubseries  POST, PUT /api/pubseries
               DELETE /api/pubseries/<pubseriesid>
api_shorts     DELETE /api/shorts/<shortid>
               GET /api/shorts/<shortid>
api_tags       GET /api/filter/tags/<pattern>
               PUT /api/tags
               DELETE /api/tags/<tagid>
api_works      DELETE /api/works/<workid>
               GET /api/works/<workid>
               GET /api/works/<workid>/awards
               DELETE /api/works/<workid>/read/<userid>
               POST /api/works/omnibus
               POST /api/works/random/incomplete
               POST, PUT /api/works/read
               GET /api/works/read/<userid>
               GET /api/works/shorts/<workid>
               GET /api/worksbyauthor/<authorid>
```

- [x] **Step 1:** Read each view; write one test per branch no test
  runs. Typical: `abc` as id, a short filter pattern, broken JSON, an
  empty body. Pin status and `msg`. Done, 59 cases: text (or `0`)
  as the id in 32 requests, a filter pattern of one letter in 3,
  a body that is no JSON in 22 (broken JSON, no body, and a byte
  that is not UTF-8 where the view takes that for broken JSON), a
  new pubseries without a name, and the 500 of a contributor update
  that failed (the update is replaced by a stand-in: a database
  error cannot be ordered).
  Where the message carries the JSON parser's own words, only its
  beginning is pinned.
- [x] **Step 2:** If a branch answers with an unhandled exception,
  pin that (`pytest.raises`) and add a line to "Found on the way".
  Do not fix it here. No branch of the 36 does. Their neighbourhood
  does, found by sending each view the next odd thing: JSON of
  another shape, bytes that are not UTF-8, `²` as an id. 18 such
  requests are pinned by the exact type of the exception, and one
  that is caught and answered 500 "Database error occurred". They
  hold a port to the same failures; Task 10 keeps the test client
  handing exceptions on.
- [x] **Step 3:** G3: 2,267 passed, none skipped, the 2 `network`
  tests left out; coverage 80.58 %. Every listed view is above
  60 %: 34 at 100 %, `api_workreadremove` at 83 % and
  `api_workreadlist` at 75 %, each with a branch that cannot run
  ("Found on the way"). No view is under 60 % any more; three sit
  at 60 % (`POST /api/password/forgot`, `POST /api/password/reset`,
  `POST, PUT /api/issues`). No snapshot file differs. G5, G6. No
  application code changed, so the dev backend was not reloaded.

**Commit:** `Tests for untested branches of 36 API views`

### Task 5: Tests and scripts without Flask-only APIs

So that the suite does not depend on which stack answers.

**Files:**
- Create: `tests/support/tokens.py`, `tests/test_support_tokens.py`,
  `tests/test_db_session.py`
- Modify: `tests/conftest.py` (`db_session`, `create_test_users`)
- Modify: the tests with `app.app_context()` blocks:
  `test_edition_work_link.py` (7), `test_works.py` (6),
  `test_edition_contributors.py` (6), `test_work_contributors.py` (5),
  `test_editions.py` (2), `test_publisherpage.py`, `test_bookindex.py`,
  `test_award_import_preview.py`; and `test_http_contract.py`
- Modify: `tests/scripts/setup_e2e_db.py`, `setup_test_db.py`,
  `mint_reset_token.py`, `record_scraper_pages.py`
- Modify: `pyproject.toml`, `pdm.lock` (PyJWT as a direct dependency;
  2.13.0 is already installed through Flask-JWT-Extended)

**Interfaces:**
- `db_session`: a plain SQLAlchemy session on the test database, new
  for each test and closed after it, so what was not committed is
  rolled back; no Flask-SQLAlchemy.
- `mint_token(identity, *, kind='access', expires_delta=None,
  claims=None) -> str` with PyJWT and the app's `JWT_SECRET_KEY`; the
  same claims Flask-JWT-Extended writes. Without `claims` those are
  the library's eight, as with `create_access_token(identity=...)`.
- `app_claims(name, *, admin=False) -> dict`: the three claims
  `/api/login` adds, to pass as `claims`.

- [x] **Step 1:** Replace every `with app.app_context():` and
  `db.session` in tests and test scripts with the plain session.
  The plain session is `with new_session() as session:`: the
  function the application itself uses, in both stacks; it needs no
  application context, and the `with` closes it. Each block has
  its own session, as it had (Flask-SQLAlchemy's was new for every
  context). The fixtures keep their `app` argument: that fixture
  sets the address `new_session()` connects to.
  `test_award_import_preview.py` was more than a block: its
  `award_id` fixture held an application context open for the whole
  test, so every request of the test shared one `g`. Now each
  request has its own.
  `record_scraper_pages.py` only lost its context; the functions it
  calls are those `test_scrapers.py` calls without one.
- [x] **Step 2:** The two expired-token tests (`test_publisherpage.py`,
  `test_bookindex.py`) use `mint_token(..., expires_delta=-10 s)`; they
  still get 401 `Token has expired`. So does the expired case of
  `tests/api/test_http_contract.py`: `mint_token` replaces its
  `_signed_again()`, the one place there that asks Flask for the key.
- [x] **Step 3: New tests** in `tests/test_support_tokens.py` (10
  cases):
  - `test_minted_token_is_accepted`: an admin route answers 200;
    `test_minted_token_of_a_user_is_no_admins`: 403 there.
  - `test_minted_token_has_the_apps_claims` (access and refresh):
    header, claim names, value types, lifetime and every value that
    does not vary are those of a token from `/api/login`.
  - `test_without_claims_only_the_librarys_are_written`,
    `test_a_claim_given_replaces_the_one_written`,
    `test_claims_reach_the_handler`
  - `test_minted_expired_token_is_refused`
  - `test_minted_refresh_token_is_taken_by_the_refresh_route`,
    `test_minted_refresh_token_is_no_access_token`

  And `tests/test_db_session.py` (2 cases): the fixture gives a
  `Session` on `suomisf_test`, and what a test did not commit is gone
  afterwards. Checked by making the fixture commit: the second test
  then fails.
- [x] **Step 4:** `rg "app_context|flask_jwt_extended|db\.session"
  tests` finds nothing outside `tests/conftest.py`'s `app` fixture:
  one line, a comment there. The fixture and
  `tests/scripts/update_snapshots.py` still set Flask-SQLAlchemy's
  engine (`db._app_engines`), which nothing reads any more and the
  pattern does not see. Those lines go with `db` itself (Task 40).
- [x] **Step 5:** G3: 2,279 passed (2,267 and the 12 new), none
  skipped, the 2 `network` tests left out; coverage 80.58 %, as
  before; no snapshot file differs. G4: the full chromium run, 559
  passed, and the `password-reset` project, 1 passed (it runs
  `mint_reset_token.py`). The scripts were also run by hand against
  `suomisf_test`: `setup_e2e_db.py` (the rows it seeds counted),
  `setup_test_db.py --users-only` with the users there and without
  them, `mint_reset_token.py` for Test User and for nobody.
  `record_scraper_pages.py` was not run: it asks the live shops.
  `pdm lock --refresh` changed one line of `pdm.lock`, the content
  hash; nothing was installed. G5, G6. No application code changed,
  so the dev backend was not reloaded.

**Commit:** `Tests: plain SQLAlchemy sessions and PyJWT tokens`

### Task 6: impl layer free of Flask and of the route modules

Three places below the API layer reach for Flask. And two pieces of
logic sit in route modules although other code imports them; Task 38
deletes those modules. Behaviour stays.

**Files:**
- Create: `app/identity.py` (`current_user_id() -> Optional[str]`; for
  now it calls `get_jwt_identity()`)
- Modify: `app/impl_logs.py`, `app/impl_changes.py` (use it)
- Modify: `app/impl_feedback.py`, `app/api_feedback.py` (the API layer
  reads `X-Real-IP` / `remote_addr` and passes the address in;
  `impl_feedback` no longer imports `flask.request`)
- Modify: `app/impl_searchhits.py`, `app/api.py`: `search_with_fts`
  (`app/api.py` lines 321-583) moves into `impl_searchhits.py` with
  the two names it needs (`Any`, `SearchResult`); the import inside
  `search_hits` (line 152) goes. No handler calls the function.
  `app/api.py` drops the imports it no longer uses.
- Create: `app/impl_pageview.py`; modify `app/api_pageview.py`: the
  address lookup and the user-agent parsing move (`_requests`,
  `_ua_parse`, `BOT_UA_RE`, `BOT_BROWSER_RE`, `_parse_ua`,
  `_lookup_ipapi`, `_get_location`); the route module imports the
  four names its handler uses. `_is_valid_path`, `_cutoff`,
  `_require_admin` and `_days_param` stay with the handlers.
- Modify: `tests/api/test_searchhits.py` (line 11) and
  `tests/api/test_pageview.py` (line 12): the import line only. The
  stub of `pageview._requests.post` works as before.
  `tests/api/test_search.py`: its docstring names the old place.
- Modify: `tests/test_code_rules.py`
- Test: `tests/api/test_feedback.py`, `tests/api/test_change_log.py`,
  `tests/test_identity.py` (new)
- Modify: `docs/search-sorting.md` (it names the function's place)

- [x] **Step 1: Failing test first.** In `tests/test_code_rules.py`,
  `test_only_the_app_imports_route_modules`: by parsing every `.py`
  under `app/`, `scripts/` and `tests/`, no file but
  `app/__init__.py` imports one of the 26 route modules. It failed
  and named `app/impl_searchhits.py:152 api`,
  `tests/api/test_pageview.py:12 api_pageview` and
  `tests/api/test_searchhits.py:11 api`, nothing else. The 26
  modules are read from the frozen inventory, and
  `test_the_app_imports_every_route_module` holds them to what
  `app/__init__.py` imports. Three more tests are for the parser
  itself, `route_module_imports()`: the forms of import it finds
  (also inside a function), relative imports resolved from the
  file's package, and imports that are none of its business.
- [x] **Step 2:** Made. The moved text is the same to the byte,
  compared with `diff` against the commit before: `search_with_fts`
  is lines 321-583 of the old `app/api.py`, the pageview block its
  file's lines 18-34 and 48-140. `app/api.py` no longer imports
  `SearchResult`; `app/api_pageview.py` no longer imports `re`,
  `Optional`, `requests` and `Session`. `client_ip()` is in
  `app/api_feedback.py`, unchanged. In `app/impl_logs.py` the
  `try`/`except RuntimeError` around `get_jwt_identity()` is now
  inside `current_user_id()`.
- [x] **Step 3: New tests**
  - `test_limit_uses_x_real_ip_before_socket_address` in
    `test_feedback.py`. The existing `test_the_send_limit` pinned
    that another `X-Real-IP` is counted by itself. Not pinned: with
    no header, or an empty one, the socket's address counts; and the
    hash stored is the header address's. `_send(..., ip=None)` sends
    no header.
  - `test_change_is_logged_under_the_callers_id` was not needed:
    `LogWatch.find()` in `test_change_log.py` compares the user id
    of every row it finds with the admin's. What was not pinned is
    who the server log names when a change is deleted, the line
    that changed in `app/impl_changes.py`:
    `test_change_delete_leaves_trace` now reads
    `deleted by user <admin id>: ` there.
  - `tests/test_identity.py`: `test_nobody_outside_a_request`. It
    builds no request, so it imports no web framework and Task 5's
    `rg` still finds nothing; Task 9 adds the test with a request
    in each stack.

  Checked by breaking the code twice. `current_user_id()` answering
  another user's id: 24 tests of `test_change_log.py` fail, the
  trace assertion among them. `client_ip()` with the socket's
  address as the default of `headers.get()` instead of `or`: only
  the new feedback test fails. Then `client_ip()` reading the
  socket alone, and `current_user_id()` not catching
  `RuntimeError`: both limit tests and the identity test fail.
- [x] **Step 4:** `rg "^from flask|^import flask" app/impl*.py` shows
  only `impl_users.py` (Task 37 handles it): three lines.
- [x] **Step 5:** G1: 132 passed in the seven test files and
  `test_lint_baseline.py`. G3: 2,286 passed (2,279 and the 7 new:
  5 in `test_code_rules.py`, 1 in `test_feedback.py`, 1 in
  `test_identity.py`), none skipped, the 2 `network` tests left
  out; coverage 80.58 % (13,994 of 17,024 statements), 280 of 280
  routes reached; no snapshot file differs; ruff 638 findings in 22
  files, as the baseline. G4, as this is the end of the phase and
  the first task that changes application code: chromium 559
  passed, `password-reset` 1 passed; firefox 558 passed and 1
  failed, `shortindex-new.spec.ts:72`, a page this task does not
  touch. That spec then passed 5 times out of 5 and a second full
  firefox run passed all 559 ("Found on the way"). G5:
  `generate_api_docs.py` was not run into the commit (see G5 and
  "Found on the way"). G6: the dev backend was reloaded and
  answered `GET /api/searchhits?q=asimov` (200, 39 hits),
  `POST /api/feedback` with an unknown `kind` (400 "Valitse
  aihe.", nothing saved), `POST /api/p` from curl (204, a bot:
  nothing saved) and `GET /api/countries` (200).

**Commit:** `impl layer: no flask.request, no imports from route modules`

---

## Phase 1: The ASGI host

FastAPI arrives, but no route moves: at the end of this phase every
request still reaches Flask, through the new entrypoint.

### Task 7: Packages

**Files:**
- Modify: `pyproject.toml`, `pdm.lock`

Add `fastapi>=0.170.1`, `a2wsgi`, `python-multipart` (FastAPI needs it
for uploads, [request files][fa-files]); dev: `httpx2` (Starlette's
test client is built on it, [test client][st-test]).

The newest release, at once (D13). FastAPI 0.170.0 is the first
version that answers `HEAD` on a GET route
([release notes][fa-head]). The newest on 2026-12-29 is 0.170.1,
out on 2026-12-28 like 0.170.0; it corrects the `Content-Length` of
a 205 answer ([releases][fa-rel]). Read the releases page again on
the day of the download and take what is newest then.

- [x] **Step 1:** Download the wheels and everything the resolver adds
  (Starlette, Pydantic and so on) into a new empty folder; do not
  install yet. Done on 2026-12-29, into
  `~/Downloads/suomisf-fastapi-intake-2026-12-29/`: 13 wheels, 3.3 MB,
  their SHA-256 sums in the file of the same name with
  `.SHA256SUMS` beside the folder. `pdm add --dry-run` named them and
  changed nothing; no package already locked changes version.

  | Package | Version | Asked for by |
  |---|---|---|
  | fastapi | 0.170.1 | this plan |
  | starlette | 1.11.2 | fastapi |
  | pydantic | 2.14.4 | fastapi |
  | pydantic-core | 2.50.5 | pydantic |
  | annotated-types | 0.9.0 | pydantic |
  | typing-inspection | 0.4.5 | fastapi, pydantic |
  | annotated-doc | 0.0.7 | fastapi |
  | opentelemetry-api | 1.46.2 | fastapi |
  | a2wsgi | 1.10.11 | this plan |
  | python-multipart | 0.0.37 | this plan |
  | httpx2 | 2.18.4 | this plan (dev) |
  | httpcore2 | 2.18.4 | httpx2 |
  | truststore | 0.10.5 | httpx2, httpcore2 |

  Read from the wheels' metadata, nothing run: everything else they
  ask for is locked already (anyio, typing-extensions, idna, h11).
  `opentelemetry-api` is FastAPI's own requirement (`>=1.44.0`).
  `httpx2-jsfetch` is asked for on emscripten only and was not
  downloaded. `pydantic-core` is the one compiled package: the
  wheel is this machine's, Linux x86_64 for Python 3.12; a server
  of another kind would install another file.
- [ ] **Step 2:** The owner types `/security-pipeline intake
  ~/Downloads/suomisf-fastapi-intake-2026-12-29` and decides on what
  it finds.
- [ ] **Step 3:** `pdm add` the four. Then check that the lock
  gained these 13 packages at these versions and nothing else, and
  that the lock's hash for each scanned file is the file's own. If
  the resolver chose anything else (a release that came out in
  between), stop before installing: it has not been scanned.
- [ ] **Step 4:** G3: nothing uses the packages yet, so the result
  equals Task 6's.
- [ ] **Step 5:** G6.

Optional: FastAPI ships a skill for coding agents
(`uvx library-skills`, [release notes][fa-head]). It needs its own
intake scan.

**Commit:** `Add FastAPI, a2wsgi, python-multipart and httpx2`

### Task 8: Core of the new stack

Everything a router needs except auth; no route yet.

**Files:**
- Create: `app/request_context.py`, `app/web/__init__.py`,
  `app/web/main.py`, `app/web/dispatch.py`, `app/web/middleware.py`,
  `app/web/errors.py`, `app/web/responses.py`, `app/web/compat.py`,
  `app/web/routers/__init__.py` (`ROUTERS = []`), `asgi.py`
- Modify: `app/route_helpers.py` (`new_session()`)
- Test: `tests/test_web_compat.py`, `tests/test_web_responses.py`,
  `tests/test_web_middleware.py`, `tests/test_web_dispatch.py`,
  `tests/test_web_errors.py`, `tests/test_web_main.py`,
  `tests/test_code_rules.py`
- Create: `tests/fixtures/contract/frozen_files.json`; modify
  `tests/scripts/route_inventory.py` (`--freeze <file>` records a
  hash)

**Interfaces:**
- `create_asgi_app(max_concurrency=None, request_timeout=None)` in
  `app/web/main.py` returns the tree under "How the two stacks live
  together"; `None` means "from the environment". FastAPI is created
  with `docs_url`, `redoc_url`, `openapi_url` set to `None` and
  `redirect_slashes=False` ([FastAPI reference][fa-ref]).
- The FastAPI app's lifespan ([lifespan events][fa-life]) calls
  `start_watcher()` and then writes one line at `info` through
  `app.logger`, with the process id; `start_watcher()` itself logs
  nothing. gunicorn's `asgi` worker runs the lifespan when the worker
  starts ([gunicorn ASGI worker][gu-asgi]), so each worker has one
  watcher, as with `wsgi.py` today. Nothing else starts it: `asgi.py`
  only builds the app.
- `NormalizePath`, outermost and for both stacks. It merges doubled
  slashes in the path (`//static/x`, `/api//x`). And when the path
  with a slash added is a rule that ends with one, it adds the
  slash. That list is built from the route tables of both stacks and
  holds `/api/roles` alone today. So no route is declared twice and
  the inventory keeps its 280 (accepted difference 5). It sets `path`
  and `raw_path`, and leaves the query and other scope types alone.
- `frozen_files.json`: the SHA-256 of each Flask file that has a
  FastAPI copy, taken when the copy was made. This task records
  `app/api_helpers.py` (copy: `app/web/responses.py`); Task 9 adds
  `app/api_jwt.py`, and every port adds its route modules. It is how
  a merge of `master` shows that a copy has to follow (D6).
- `StrictRoute` (the `route_class` of every router): raises `TypeError`
  when a handler returns anything but a `Response`.
- `app/web/responses.py`: `make_api_response`, `make_api_error` and
  `make_response(body, status)` under the names the handlers already
  use, built from `starlette.responses.Response`
  ([returning a Response][fa-resp]).
- `CompatRequest` and the dependency `compat_request` in
  `app/web/compat.py`: exactly the ten `flask.request` members in use:
  - `args.get(key, default=None, type=None)` (a failed conversion
    gives the default) and `args.to_dict()`
  - `method`, `headers`, `remote_addr`, `content_length`;
    `remote_addr` is `None` when the scope has no client, as behind
    production's unix socket (Flask gives `''` there; both callers
    write `or ''`)
  - `data`: the raw body; empty for form and multipart bodies
  - `get_json(force=False, silent=False)` and `json`: evaluated when
    the handler asks; they raise the Werkzeug exceptions Flask raises
    (`UnsupportedMediaType`, `BadRequest`)
  - `files`, `form`: parsed by the dependency for form bodies; a file
    has `filename`, `save(path)`, `read()`, `stream`; a body that
    cannot be parsed gives empty mappings, it does not raise
- `app/web/errors.py`: `HTTPException`, Werkzeug's `HTTPException`
  (`abort()` in `route_helpers.py`, and what `CompatRequest` raises),
  and any other exception (500, logged) all answer `{"msg": ...}`
  ([handling errors][fa-err]). For an unhandled exception the text
  is always `Internal Server Error`: the exception and its traceback
  go to the log, not into the answer.
- `SUOMISF_MAX_CONCURRENCY` (default 2, D8): requests in flight per
  process, for both stacks; also the size of a2wsgi's thread pool
  ([a2wsgi][a2wsgi]). A request over the limit waits; none is refused.
- `SUOMISF_REQUEST_TIMEOUT` (seconds, default 30, 0 = off, D9): the
  watchdog, part of `ConcurrencyLimit`, which knows what is in flight
  in both stacks. Once a second it looks for a request older than the
  limit. If there is one it logs method, path and age at `critical`
  and sends its own process `SIGTERM`: the worker takes no new
  requests, the others in it finish, gunicorn starts a new worker.
  A stuck thread can keep the old process alive; then gunicorn kills
  it after `--timeout`, as it kills any worker that went silent. The
  checking task starts with the first request. Tests and scripts
  build the app with `request_timeout=0`.

Sketches (not run):

```python
# app/web/dispatch.py
class Dispatcher:
    """Send a request to the new app when it owns the path."""

    def __init__(self, new_app: ASGIApp, legacy_app: ASGIApp,
                 owned: list[re.Pattern[str]]) -> None:
        self.new_app = new_app        # CORS-wrapped FastAPI app
        self.legacy_app = legacy_app  # a2wsgi(Flask app)
        self.owned = owned            # one pattern per route path

    async def __call__(self, scope: Scope, receive: Receive,
                       send: Send) -> None:
        if scope['type'] != 'http' or self.owns(scope['path']):
            await self.new_app(scope, receive, send)
        else:
            await self.legacy_app(scope, receive, send)

    def owns(self, path: str) -> bool:
        return path.startswith('/static/') or any(
            rx.fullmatch(path) for rx in self.owned)
```

```python
# app/web/main.py
@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    start_watcher()  # its own flag makes a second call do nothing
    app.logger.info('kirjasampo check watcher started, pid %s',
                    os.getpid())
    yield
```

```python
# app/route_helpers.py
def new_session() -> Any:
    engine = create_engine(db_url, poolclass=NullPool)
    session = sessionmaker(bind=engine)()
    ctx = request_context.current.get()
    if ctx is not None:              # a request served by FastAPI
        ctx.sessions.append(session)
    elif has_app_context():          # a request served by Flask
        g.setdefault('db_sessions', []).append(session)
    return session
```

`RequestContextMiddleware` is a plain ASGI middleware. It sets a fresh
context object at the start of every request and closes the sessions in
a `finally`, in a worker thread. Handlers run in Starlette's thread
pool ([FastAPI on `def` endpoints][fa-async], [thread pool][st-pool]);
they see the same object, so sessions they open are found afterwards.

- [ ] **Step 1: `tests/test_web_compat.py`**, each case against what
  Werkzeug gives for the same request:
  - `test_args_get_with_default_and_type` (number, text, missing)
  - `test_args_to_dict`
  - `test_data_is_the_raw_body`,
    `test_data_is_empty_for_form_bodies`
  - `test_get_json_ok`, `test_get_json_wrong_content_type_is_415`,
    `test_get_json_broken_is_400`, `test_get_json_silent_gives_none`
  - `test_json_errors_wait_until_the_handler_asks`
  - `test_files_and_form`, `test_file_save_and_read`,
    `test_unparsable_multipart_gives_no_files`
  - `test_headers_remote_addr_content_length_method`
  - `test_remote_addr_is_none_without_a_client`
- [ ] **Step 2: `tests/test_web_responses.py`**
  - `test_same_bytes_and_content_type_as_flask_helpers`: a table of
    `ResponseType` values (dict, list, text, non-ASCII, an error dict
    with `msg`, statuses 200, 201, 400, 404, 511) through both
    `app.api_helpers` and `app.web.responses`.
  - `test_strict_route_refuses_dict_str_tuple`
- [ ] **Step 3: `tests/test_web_middleware.py`**
  - `test_doubled_slashes_are_merged` (`//static/x`, `/api//a`, query
    untouched)
  - `test_final_slash_is_added_for_a_slash_rule`: `/api/roles`
    reaches the handler of `/api/roles/`, with no redirect.
  - `test_no_slash_is_added_elsewhere`: `/api/works/` stays 404.
  - `test_slash_rules_come_from_both_route_tables` (a throwaway
    FastAPI route `/x/`, and Flask's `/api/roles/`)
  - `test_sessions_closed_after_request`
  - `test_sessions_closed_when_handler_raises`
  - `test_no_context_outside_a_request` (a script's `new_session()`
    registers nowhere)
  - `test_two_requests_do_not_share_sessions`
  - `test_concurrency_limit_holds_the_extra_request`
  - `test_concurrency_limit_defaults_to_two`
  - `test_watchdog_fires_for_a_request_over_the_limit` (the action is
    injected: a unit test sends no signal)
  - `test_watchdog_is_quiet_for_fast_requests`
  - `test_watchdog_is_off_at_zero`
  - `test_watchdog_logs_method_path_and_age`
- [ ] **Step 4: `tests/test_web_dispatch.py`**
  - `test_owned_path_goes_to_new_app`,
    `test_other_path_goes_to_flask`
  - `test_owned_path_wrong_method_is_405_not_flask`
  - `test_int_route_does_not_own_text_path`
  - `test_static_goes_to_new_app`, `test_lifespan_goes_to_new_app`
- [ ] **Step 5: `tests/test_web_errors.py`**
  - `test_http_exception_body_is_msg`
  - `test_werkzeug_abort_keeps_its_status`
  - `test_unhandled_error_is_500_with_msg_and_logged`: the body has
    the fixed text; the exception's own text is in the log and not
    in the body.
  - `test_500_and_404_carry_cors_headers`
- [ ] **Step 6: `tests/test_web_main.py`**
  - `test_lifespan_starts_the_watcher_once`: `TestClient` as a
    context manager, `start_watcher` stubbed: one call, and one log
    line with the process id.
  - `test_no_watcher_without_lifespan`: in a subprocess, after
    `import asgi`, no thread is named `kirjasampo-check-watcher`.
  - `test_docs_and_openapi_are_off`: `/docs`, `/redoc` and
    `/openapi.json` are 404.
- [ ] **Step 7:** `tests/test_code_rules.py` gains
  - `test_only_the_web_layer_imports_fastapi`: by parsing, nothing
    under `app/` outside `app/web/` imports `fastapi`, `starlette`,
    `a2wsgi` or `app.web`. So `wsgi:app` runs without the new
    packages.
  - `test_frozen_flask_files_are_unchanged`: every file in
    `frozen_files.json` has the hash recorded there. The failure
    names the file and says: repeat the change in the copy, then
    `route_inventory.py --freeze <file>`.
- [ ] **Step 8:** G3 (the existing suite still runs on Flask's client),
  G5, G6.

**Commit:** `FastAPI host: dispatcher, request context, compat request`

### Task 9: Auth for the new stack

**Files:**
- Create: `app/auth_tokens.py`, `app/web/auth.py`
- Modify: `app/identity.py` (FastAPI request first, else Flask),
  `tests/fixtures/contract/frozen_files.json` (`app/api_jwt.py`)
- Test: `tests/test_auth_tokens.py`, `tests/test_web_auth.py`

**Interfaces:**
- `app/auth_tokens.py`, no framework imports: `encode_token(kind,
  identity, claims, expires_delta=None) -> str`, `decode_token(token,
  kind='access') -> dict`, `TokenError(status, msg)`. PyJWT, as in
  FastAPI's own guide ([JWT with PyJWT][fa-jwt]).
- `app/web/auth.py` has the names of `app/api_jwt.py` and of the
  Flask-JWT-Extended functions the handlers call, so handler bodies
  need no edit:
  - dependencies: `jwt_required`, `jwt_optional`, `jwt_refresh_required`,
    `jwt_admin_required`, `jwt_self_or_admin_required('userid')`,
    `jwt_admin_or_edition_owner_required('edition_id')`,
    `jwt_admin_or_price_author_required('price_id')`
  - called inside handlers: `verify_jwt_in_request()`, `get_jwt()`,
    `get_jwt_identity()`, `optional_user_id()`, `is_self_or_admin()`,
    `forbidden_not_self()`
- The verified token lives in the request context, so the inline
  functions work in worker threads.

- [ ] **Step 1: `tests/test_auth_tokens.py`**
  - `test_new_token_is_accepted_by_flask_jwt_extended`
  - `test_flask_token_is_accepted_by_new_decoder`
  - `test_claims_and_header_are_identical` (names, types, lifetimes,
    `alg`/`typ`)
  - `test_error_table_matches_flask`: the eight cases of Task 2 give
    the same status and `msg` from `decode_token` as from a protected
    Flask route.
- [ ] **Step 2: `tests/test_web_auth.py`**, on a throwaway FastAPI app:
  - `test_admin_required` (no token 401, user 403 with the same bytes
    as Flask's, admin passes)
  - `test_self_or_admin`, `test_edition_owner`, `test_price_author`
  - `test_optional_user_id` (none, bad token gives `None`, expired
    raises 401)
  - `test_refresh_required`
  - `test_auth_answers_before_the_body_is_looked_at`: an admin route,
    no token, broken JSON: 401, not 400.
  - `test_current_user_id_in_both_stacks`
- [ ] **Step 3:** G3, G5, G6.

**Commit:** `FastAPI host: tokens with PyJWT, auth dependencies`

### Task 10: The test suite goes through the ASGI entrypoint

From here every existing test exercises the real path: dispatcher,
a2wsgi, Flask. This is the acceptance test of the host.

**Files:**
- Create: `tests/support/http_client.py`,
  `tests/test_http_client_adapter.py`
- Modify: `tests/conftest.py` (`client` is the adapter around
  `create_asgi_app()`; new `flask_client` keeps Flask's own client),
  `tests/support/rawpath.py`
- Modify: `tests/scripts/update_snapshots.py`, `tests/scripts/golden.py`

**Interfaces:**
- The adapter wraps `starlette.testclient.TestClient` with
  `follow_redirects=False`, `client=('127.0.0.1', 50000)` and
  `base_url='http://localhost'`, the values Flask's client has; the
  defaults differ ([test client][st-test]). It is not used as a context
  manager, so the lifespan does not start the watcher.
- It takes what the suite passes to Flask's client: `headers=`,
  `json=`, `data=` (bytes or text as the body; a dict as a form; a
  dict with `(fileobj, name)` tuples as multipart), `content_type=`,
  `query_string=`, `follow_redirects=`.
- Its answers have `status_code`, `data`, `json` (`None` unless the
  content type is JSON), `get_json(force, silent)`,
  `get_data(as_text)`, `headers`, `text`.
- Methods: `get`, `post`, `put`, `delete`, and also `options` and
  `head`, which `tests/api/test_http_contract.py` uses (Task 2).
  `get_raw()` of `tests/support/rawpath.py` gets a second way in for
  the adapter, and `tests/test_rawpath.py` a case for it.
- An exception nothing catches reaches the test, with its own type,
  as it does through Flask's client in testing mode:
  `raise_server_exceptions` stays `True`, Starlette's default.
  `tests/api/test_untested_branches.py` pins 18 such requests with
  `pytest.raises` (Task 4). The 500 answer itself is tested in
  `tests/test_web_errors.py` with a client that has it off (Task 8).

- [ ] **Step 1: `tests/test_http_client_adapter.py`**
  - `test_json_body`, `test_text_and_bytes_body`, `test_form_body`
  - `test_multipart_with_werkzeug_style_tuples`
  - `test_query_string_dict_and_text`, `test_content_type_header`
  - `test_redirects_are_not_followed_by_default`
  - `test_answer_data_json_get_json_headers`
  - `test_json_is_none_for_text_html_answers`
- [ ] **Step 2:** Switch the `client` fixture.
- [ ] **Step 3:** G3. All 1,400-odd tests pass with no assertion
  edited. A difference is fixed in the adapter or the host.
- [ ] **Step 4:** G5, G6.

**Commit:** `Tests run through the ASGI entrypoint`

### Task 11: Parity harness and tools for two stacks

**Files:**
- Create: `tests/support/parity.py`, `tests/api/test_port_parity.py`,
  `tests/test_router_rules.py`
- Modify: `tests/support/routes.py` (reads FastAPI routes too; holds
  `NETWORK_ROUTES`), `tests/api/test_route_inventory.py`,
  `tests/api/test_route_auth.py`
- Modify: `tests/scripts/endpoint_coverage.py`, `generate_api_docs.py`

**Interfaces:**
- `served_routes()`: what the ASGI entrypoint serves: a FastAPI route
  if the path is owned, else the Flask rule. Auth kind from the route's
  dependencies, or the decorators. As in Task 1, `HEAD`, `OPTIONS`
  and the static mount are left out; FastAPI adds `HEAD` to every GET
  route.
- `tests/api/test_route_auth.py` parses `app/web/routers/*.py` as well
  as `app/api*.py`, counts a ported route once, and asserts that it
  saw as many routes as the inventory has. Its `PUBLIC_WRITE_ROUTES`
  goes by function name, and the recipe keeps function names.
- Probes, built from the inventory:
  - GET routes: each path parameter as `1`, `999999999`, `abc` and
    `ä`; each query argument the Flask view reads (found by parsing
    its source) as `1` and `abc`; anonymous, and with a user or admin
    token where the route has auth.
  - Other methods, on routes with auth: only probes that end before
    the handler: no token (401) and, on admin routes, a user token
    (403).
  - None for a route on `NETWORK_ROUTES`, whose handler fetches from
    a website, and none for a write route without an auth dependency,
    whose handler would run. Those get hand-written cases in the
    task that ports them, the outbound call stubbed for both stacks.
- `NETWORK_ROUTES`, each entry with the module it reaches. From
  reading the handlers: `GET /api/person/<personid>/images`
  (Wikimedia), `GET /api/awards/<int:award_id>/import/preview`,
  `GET /api/work/<int:work_id>/tags/import/preview`,
  `GET /api/kirjasampo/tags`, `GET /api/antikvaari/search`. The call
  graph also leads from the GET routes of adaptations and from
  `GET /api/kirjasampo/check` to modules that can fetch. Step 1
  settles it with the guard.
- Comparison of the FastAPI answer with the Flask twin's: status
  equal; body bytes equal; content type equal. `ALLOWED_DIFFS` lists
  the exceptions, each with its number under "Accepted differences".
  `NONDETERMINISTIC` lists routes compared by status and shape only
  (`/api/frontpage/random` and whatever Step 1 finds).

- [ ] **Step 1: `tests/api/test_port_parity.py`**
  - First, once: run the GET probes against Flask with
    `SUOMISF_NETGUARD=record`. Every route on the list it prints
    goes to `NETWORK_ROUTES`. Repeat until the list is empty.
  - `test_flask_answers_are_stable`: every GET probe twice against
    Flask; any that differ go to `NONDETERMINISTIC`, with the reason.
  - `test_ported_route_answers_like_its_flask_twin`: one case per
    probe of a route that FastAPI owns and Flask still has. No cases
    yet.
  - `test_every_ported_route_has_a_probe`: a generic one, or a
    hand-written case where the route gets no generic probe.
  - `test_no_generic_probe_runs_a_network_or_public_write_handler`
- [ ] **Step 2: `tests/test_router_rules.py`** (they hold for an empty
  `ROUTERS` and for every router added later):
  - `test_handlers_are_sync`
  - `test_untyped_path_parameters_are_str`: `{x}` is `str`, `{x:int}`
    is `int`.
  - `test_other_parameters_are_dependencies`: no stray query or body
    parameter.
  - `test_first_match_is_the_routes_own_handler`: for every route, a
    sample path is matched first by that route, not an earlier one.
  - `test_ported_patterns_take_no_unported_request`: for every Flask
    rule that has no FastAPI route, sample requests: each parameter
    as `1`, and as `abc` where the rule takes text, with each of the
    rule's methods. When Flask's own matcher gives the request to a
    view that is not ported, the dispatcher must not own the path.
    This is the test that fails if works is ported before Kirjasampo.
  - `test_ported_modules_are_frozen`: every Flask route module that
    has a router is in `frozen_files.json`.
  - `test_write_routes_declare_auth`: every non-GET route has an auth
    dependency, or is on `PUBLIC_WRITE_ROUTES` (6) or on
    `INLINE_AUTH_ROUTES` (3: the handler checks the token itself, in
    `PUT /api/editions/{editionid:int}/shorts` and the two public
    feedback POST routes).
- [ ] **Step 3:** `endpoint_coverage.py` lists what
  `served_routes()` serves; `generate_api_docs.py` reads
  `@router.<method>(...)` and `@router.api_route(...)` as well as
  `@app.route(...)` and lists a ported route once. Its output
  (`API_ROUTES_GENERATED.md`, `api_routes_summary.json`) dates from
  2025-07-01: regenerate both in this commit and check the count
  against the inventory (280), so that later tasks change a few
  lines of them and not thousands.
- [ ] **Step 4:** G2, G3, G5, G6.

**Commit:** `Parity test between the stacks; tools read both`

### Task 12: The server runs `asgi:app`

**Files:**
- Create: `tests/test_server_smoke.py`, `tests/support/slow_app.py`,
  `tests/api/test_no_client_address.py`,
  `tests/scripts/memory_probe.py`, `tests/test_memory_probe.py`
- Modify: `tests/test_startup_secrets.py`, `tests/pytest.ini` (marker
  `server`: it only lets you pick these tests; every full run includes
  them), `tests/support/rawpath.py` (a scope without a client),
  `CLAUDE.md`, `README.md`

`tests/support/slow_app.py` is a small ASGI app for three of the
tests: `ConcurrencyLimit` from `app/web/middleware.py`, set from the
same two environment variables, around two routes.
`/sleep/{seconds}` sleeps in a thread; `/client` answers the client
address of the scope as JSON. It opens no database.

A server that a test starts is a process of its own, where the guard
of Task 3 does not reach. So these tests call only routes that stay
inside the database, and the fixture first checks that `suomisf_test`
has no Kirjasampo check with the status `running`: the watcher would
take it up and fetch from Kirjasampo.

- [ ] **Step 1: `tests/test_server_smoke.py`, dev shape.** Starts
  `gunicorn asgi:app --worker-class asgi --workers 2 --pid <tmp>` on a
  free port against `suomisf_test`. Every server a test starts gets
  `--no-control-socket`, so it leaves the control socket of a running
  dev server alone ([gunicorn settings][gu-set]):
  - `test_server_answers_over_http`: `/api/countries` 200; `HEAD` 200;
    a preflight 200; `//static/css/suomisf.css` 200; an admin route
    without a token 401 with `msg`.
  - `test_hup_reloads_without_refusing_requests`: `kill -HUP` while
    requests run; all answered; worker pids change
    ([gunicorn signals][gu-sig]).
  - `test_one_watcher_per_worker`: the log has the lifespan's line
    (Task 8) once for each worker's process id.
  - `test_stops_cleanly_on_term`: exit status 0, pid file removed.
- [ ] **Step 2: Production shape.** The same file starts the server
  the way the unit will (D1): `--workers 5 --worker-class asgi --bind
  unix:<tmp>/suomisf.sock -m 007 --log-level info`, no pid file:
  - `test_socket_mode_lets_the_group_in`: the socket file is
    `srwxrwx---`.
  - `test_answers_over_the_unix_socket`: `/api/countries` 200 and a
    preflight 200, sent over an `AF_UNIX` socket with the standard
    library only.
  - `test_http_1_0_and_1_1_as_nginx_sends_them`: a raw
    `GET /api/countries HTTP/1.0` with `Connection: close`, then the
    same as HTTP/1.1: each gets one complete 200 and the server
    closes the connection (Review Focus 13).
  - `test_scope_has_no_client_on_a_unix_socket`, on
    `tests.support.slow_app:app`: `/client` answers `null`.
  - `test_five_workers_one_watcher_each`
  - `test_slow_request_does_not_hold_up_others`, on
    `tests.support.slow_app:app`: one `/sleep/3` in flight, then 20
    quick requests; each is answered within a second.
  - `test_request_over_the_limit_replaces_its_worker`, on the same
    app with `SUOMISF_REQUEST_TIMEOUT=1`, `--timeout 3` and
    `--graceful-timeout 2`: one `/sleep/60`. The log has the watchdog
    line, the set of worker pids changes within 10 s, and quick
    requests are answered the whole time.
- [ ] **Step 3: No client address, in process.**
  `tests/api/test_no_client_address.py` sends requests through
  `create_asgi_app()` with a scope whose `client` is `None`, as the
  unix socket gives it (`tests/support/rawpath.py`). The address
  lookup is stubbed as in `test_pageview.py`, and the guard is on;
  Discord is off in the test settings (no webhook in `.env.e2e`).
  - `test_beacon_without_a_client_address`: `POST /api/p` without
    `X-Forwarded-For` answers as it does with an address.
  - `test_feedback_without_a_client_address`: `POST /api/feedback`
    with and without `X-Real-IP`. The test deletes the rows it made.

  Both go through whichever stack owns the route, so they hold
  before and after Tasks 35 and 36.
- [ ] **Step 4: The reason for D8.** Run
  `test_slow_request_does_not_hold_up_others` once with
  `SUOMISF_MAX_CONCURRENCY=1` and note the result here. Expected: it
  fails, because a busy worker still accepts connections (Review Focus
  12). If it passes at 1 as well, tell the owner: 1 would then be the
  closer match to today's five sync workers.
- [ ] **Step 5:** `tests/test_startup_secrets.py` runs its cases for
  `import asgi` as well as `import app`.
- [ ] **Step 6: Dev server.** Start the dev backend as
  `gunicorn asgi:app --worker-class asgi --bind 127.0.0.1:5000
  --pid /tmp/gunicorn.pid` and use the site by hand for a few minutes.
- [ ] **Step 7: Memory.** Not while pytest or Playwright runs.
  `tests/scripts/memory_probe.py <entrypoint>` starts five workers on
  a unix socket against `suomisf_test`, the way the unit does (sync
  workers for `wsgi:app`, `--worker-class asgi` for `asgi:app`). It
  sends each public GET route that has no path parameter and is not
  on `NETWORK_ROUTES` three times, prints the summed resident memory
  of the workers and stops the server. Run it for `wsgi:app`, then
  for `asgi:app`, and fill in the table below. `asgi:app` more than
  a quarter above `wsgi:app`: stop and tell the owner (Review Focus
  14). `test_memory_probe_routes_are_safe` in
  `tests/test_memory_probe.py`: every route the script would call is
  GET, public, without a path parameter and not on `NETWORK_ROUTES`.
- [ ] **Step 8:** `CLAUDE.md`: the new start command; `wsgi:app` as a
  fallback that ends with Task 38 (it has a route only as long as
  the route's Flask twin exists); and a "FastAPI migration in
  progress" section with the "one editable copy" rule and a pointer
  to this plan.
- [ ] **Step 9:** G3, G5, G6.

**Commit:** `Server entrypoint asgi:app; smoke test of the real server`

| Memory of 5 workers | Value |
|---|---|
| `wsgi:app`, this task | |
| `asgi:app`, this task | |
| `asgi:app`, end of Phase 2 | |
| `asgi:app`, after Task 41 | |

### Task 13 (frontend): E2E starts the backend through `asgi:app`

**Files (in `~/src/suomisf-ui`):**
- Modify: `tests/global-setup.ts`, `tests/README.md`, `CLAUDE.md`

```ts
['asgi:app', '--worker-class', 'asgi',
 '--bind', '127.0.0.1:5001', '--workers', '8',
 '--pid', BACKEND_PID_FILE],
// env: SUOMISF_MAX_CONCURRENCY: '2'
```

- [ ] **Step 1:** In suomisf-ui, create the branch `feature/fastapi`
  from `master` (D12). Change the launcher and its comment.
- [ ] **Step 2:** Run `npm run test:e2e` three times, with workers x
  concurrency 16 x 1, 8 x 2 and 4 x 4, sampling connections as in
  Task 1. Keep the fastest whose peak is not above the baseline; write
  the three results here.
- [ ] **Step 3:** `npm run test:e2e:password-reset`, `npm test`,
  `npx tsc --noEmit`, `npm run lint`.
- [ ] **Step 4:** `tests/README.md` (the paragraph on `--workers 16`)
  and the two backend lines in `CLAUDE.md`.
- [ ] **Step 5:** Commit in suomisf-ui.

**Commit:** `E2E: backend through asgi:app`

**End of Phase 1.** Same E2E results as the baseline, on both browsers.
Dev and E2E now run through `asgi:app`; production is not touched (D4).

### Task 14 (frontend, optional): a 401 without `msg` does not throw

`src/services/auth-service.ts` line 104 reads
`error?.response?.data['msg'].includes("Token has expired")`. A 401
whose body is not an object with a string `msg` throws a `TypeError`
inside the interceptor. The backend keeps `msg` on every 401 (Task 2),
so this is a safety net, not a requirement.

**Files (in `~/src/suomisf-ui`):**
- Modify: `src/services/auth-service.ts`
- Create: `src/services/auth-service.test.ts`

- [ ] **Step 1: Failing tests:** a 401 with an HTML body, with `{}`
  and with no body each reject with the original error and start no
  refresh; a 401 with `Token has expired` still refreshes once.
- [ ] **Step 2:** Read `msg` only when it is a string.
- [ ] **Step 3:** `npm test`, `npx tsc --noEmit`, `npm run lint`,
  `npx playwright test tests/user/login-renewal.spec.ts`.

**Commit:** `Login renewal: a 401 without msg is passed on, not thrown`

---

## Phase 2: Port the modules

### The recipe (every task in this phase)

- [ ] **Step 1:** G1 on the task's fast-loop files, before any change.
- [ ] **Step 2:** Write the task's new tests. They pass now, on Flask.
- [ ] **Step 3:** Create `app/web/routers/<module>.py` with
  `router = APIRouter(route_class=StrictRoute)`. For each handler copy
  the function, docstring included, and change only this:

  | Flask | FastAPI |
  |---|---|
  | `@app.route(p, methods=['get'])` | `@router.get(p)` |
  | two methods | `@router.api_route(p, methods=[...])` |
  | `<int:x>` | `{x:int}`, parameter `x: int` |
  | `<x>`, `<string:x>` | `{x}`, parameter `x: str` |
  | `@jwt_admin_required()` | `dependencies=[Depends(...)]` |
  | `request.` in the body | add the `compat_request` parameter |
  | `(text, status)`, `jsonify` | `make_response(text, status)` |

  Imports come from `app.web.responses`, `app.web.auth` and
  `app.web.compat` instead of `flask`, `app.api_helpers` and
  `app.api_jwt`. `app.logger` and `app.config` stay. Module-level
  helpers (`_json_body()`, `_me()`, `_is_admin()` and the like) are
  copied too; one that uses `request` takes it as an argument. A
  copied line over 79 characters is wrapped (ten in adaptations, one
  in works); nothing else in a body changes.
- [ ] **Step 4:** Put static paths before the parameter paths they
  could be mistaken for. Add the router to `ROUTERS`, and freeze the
  twin: `route_inventory.py --freeze app/api_<module>.py`.
- [ ] **Step 5:** If the task has a **Network** line or a write route
  without auth: write those parity cases by hand, with the outbound
  call stubbed for both stacks (`tests/support/stubs.py`).
- [ ] **Step 6:** G2. The parity test now has this module's cases; all
  equal, or the difference is one of the accepted ones and listed.
- [ ] **Step 7:** G1 again, then G3. No snapshot changed.
- [ ] **Step 8:** G4, G5, G6. Summary: "wiki: nothing needed".

The Flask file is not touched. Before and after, one handler:

```python
# app/api_pubseries.py (stays)
@app.route('/api/pubseries/<pubseriesid>', methods=['delete'])
@jwt_admin_required()  # type: ignore
def api_deletepubseries(pubseriesid: str) -> Response:
    ...

# app/web/routers/pubseries.py (new)
@router.delete('/api/pubseries/{pubseriesid}',
               dependencies=[Depends(jwt_admin_required)])
def api_deletepubseries(pubseriesid: str) -> Response:
    ...  # the same lines


@router.api_route('/api/pubseries', methods=['PUT', 'POST'],
                  dependencies=[Depends(jwt_admin_required)])
def api_createupdatepubseries(
        request: CompatRequest = Depends(compat_request)) -> Response:
    ...  # the same lines; request.data, request.method work
```

Standard new tests, wherever a module has them: for every route that
reads `request.data` or `get_json`, one test with broken JSON and one
with an empty body, with an admin token (status and `msg` pinned on
Flask). Named below as "body tests (n routes)". Each task also gains
its parity cases without writing anything.

### Task 15: countries and roles (pilot)

- **Routers:** `countries.py`, `roles.py`. **Routes:** 4, public GET.
- **Watch:** `/api/roles/` is the only rule ending with a slash; the
  frontend calls `roles/` and `roles/<target>`. Declare `/api/roles/`
  only: `NormalizePath` (Task 8) brings `/api/roles` to it, so the
  inventory test sees no extra route.
- **Fast loop:** `test_misc`, `test_public_reads`, `test_http_contract`
- **New tests:** none beyond parity.
- **E2E first:** `admin/forms.spec.ts`, `anon/stats.spec.ts`
- [ ] The recipe. Then read the diff between each Flask handler and
  its copy; correct the recipe in this file if it had to bend.

**Commit:** `FastAPI: countries and roles`

### Task 16: general reads from `api.py`

- **Router:** `general.py`. **Routes:** the 11 GET routes of
  `app/api.py` (bindings, genres, front page, latest covers, three
  filters, edition work, search hits). The five login routes wait for
  Task 37. `app/api.py` is frozen whole all the same: if a merge of
  `master` changes only those five, record the hash again.
- **Watch:** `/api/frontpage/random` is random: status and shape only.
- **Fast loop:** `test_searchhits`, `test_public_reads`,
  `test_filters`, `test_misc`, `test_search`
- **New tests:** none beyond parity and Task 4.
- **E2E first:** `admin/front-new.spec.ts`, `anon/search.spec.ts`,
  `admin/search-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: general reads`

### Task 17: stats

- **Router:** `stats.py`. **Routes:** 41, all public GET.
- **Watch:** 64 `request.args` reads, 60 with `type=`: this proves
  `CompatRequest.args` at scale. One handler builds its answer by
  hand. `test_post_filterworks_empty_filter` expects 405.
- **Fast loop:** `test_stats`, `test_list_payloads`
- **New tests:** `test_int_argument_falls_back_on_text` in
  `test_stats.py`: one route with a `type=int` argument answers the
  same for `abc` as without the argument.
- **E2E first:** `anon/stats.spec.ts`, `anon/stats-filters.spec.ts`,
  `admin/stats-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: stats`

### Task 18: pubseries

- **Router:** `pubseries.py`. **Routes:** 8 (2 admin, 1 optional).
- **Watch:** the first module with admin writes, a raw JSON body and
  optional auth.
- **Fast loop:** `test_pubseriespage`, `test_series_publishers`,
  `test_admin_roundtrips`
- **New tests:** body tests (1 route, both methods).
- **E2E first:** `admin/pubseries.spec.ts`,
  `admin/pubseries-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: pubseries`

### Task 19: bookseries

- **Router:** `bookseries.py`. **Routes:** 8 (3 admin).
- **Fast loop:** `test_series_publishers`, `test_bookseries_tags`,
  `test_bookseriespage`, `test_admin_roundtrips`
- **New tests:** body tests (1 route).
- **E2E first:** `admin/bookseries.spec.ts`,
  `admin/bookseries-new.spec.ts`, `admin/bookseries-tags.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: bookseries`

### Task 20: publishers

- **Router:** `publishers.py`. **Routes:** 8 (2 admin, 1 optional).
- **Watch:** `test_publisherpage.py` has one of the two tests that an
  expired token on an optional-auth route gets 401
  `Token has expired`.
- **Fast loop:** `test_publisherpage`, `test_series_publishers`,
  `test_publisherindex`, `test_admin_roundtrips`
- **New tests:** body tests (1 route).
- **E2E first:** `admin/publisher.spec.ts`,
  `admin/publisher-new.spec.ts`, `admin/publishers-new.spec.ts`,
  `user/publisher-version.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: publishers`

### Task 21: magazines and articles

- **Routers:** `magazines.py`, `articles.py`. **Routes:** 7 + 3
  (3 admin).
- **Watch:** `api_getmagazinepublisher` and `api_getmagazinetags`
  return `(text, status)` tuples: use `make_response`. Both are
  stubs that return `("", 0)`; `TestMagazineStubs` pins status 0 and
  an empty body (Task 3). Behind gunicorn no client can read that
  answer, and the frontend calls neither route. Ask the owner before
  this task: delete the two routes on `master`, or answer 501. The
  test and the inventory change with the decision; a port that can
  only answer something else than 0 is not "the same".
- **Fast loop:** `test_magazines_issues`, `test_articles`,
  `test_entities`
- **New tests:** body tests (magazines, 1 route with two methods).
- **E2E first:** `admin/magazine.spec.ts`,
  `admin/magazine-new.spec.ts`, `admin/magazines-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: magazines and articles`

### Task 22: changes

- **Router:** `changes.py`. **Routes:** 6 (1 admin, 2 optional).
- **Watch:** `request.args.to_dict()` with `optional_user_id()`.
- **Fast loop:** `test_latestfeed`, `test_change_log`,
  `test_public_reads`
- **New tests:** `test_changefeed_with_expired_token_is_401` in
  `test_latestfeed.py`, if no test pins it yet.
- **E2E first:** `admin/latest-changes-new.spec.ts`,
  `anon/work-history.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: changes`

### Task 23: worklinks

- **Router:** `worklinks.py`. **Routes:** 4, all admin.
- **Watch:** the body is read in a module helper, `_json_body()`.
- **Fast loop:** `test_worklink_sources`
- **New tests:** body tests (2 routes).
- **E2E first:** `admin/work.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: worklinks`

### Task 24: shorts

- **Router:** `shorts.py`. **Routes:** 7 (3 admin).
- **Fast loop:** `test_shorts`, `test_editor_saves`,
  `test_edition_shorts`, `test_shortindex`
- **New tests:** body tests (1 route).
- **E2E first:** `admin/short.spec.ts`, `admin/short-new.spec.ts`,
  `admin/shortindex-new.spec.ts`, `admin/shorts-picker.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: shorts`

### Task 25: awards

- **Router:** `awards.py`. **Routes:** 15 (7 admin), 5 with `int`
  parameters.
- **Watch:** `/api/people/{person_id:int}/awarded` lives here. Until
  Task 27 a text id on that path still reaches Flask's people handler,
  because an `int` route does not own a text path. `awards` must stay
  before `people` in `ROUTERS`.
- **Network:** `GET /api/awards/{award_id:int}/import/preview` fetches
  the award's source page: hand-written parity cases, the fetch
  stubbed with the captured page, as in `test_award_import_preview`.
- **Fast loop:** `test_awards`, `test_award_import_preview`,
  `test_editor_saves`
- **New tests:** body tests (6 routes).
- **E2E first:** `admin/award-admin.spec.ts`,
  `admin/award-new.spec.ts`, `admin/awards-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: awards`

### Task 26: tags

- **Router:** `tags.py`. **Routes:** 18 (10 admin).
- **Watch:** `/api/tags/types` and `/api/tags/similar` go before
  `/api/tags/{tag_id}`.
- **Fast loop:** `test_tags`, `test_tag_similar`, `test_tagindex`,
  `test_name_trimming`, `test_bookseries_tags`
- **New tests:** body tests (4 routes).
- **E2E first:** `admin/tag.spec.ts`, `admin/tag-new.spec.ts`,
  `admin/tags-new.spec.ts`, `admin/tag-similar.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: tags`

### Task 27: people and wikimedia

- **Routers:** `people.py`, `wikimedia.py`. **Routes:** 14 + 1
  (5 admin).
- **Watch:** `/api/person/{personid}/images` is GET in wikimedia and
  POST in people: they move together. Two handlers call
  `asyncio.run()`; they now run in a worker thread. `_image_cache` is
  shared by the threads of a process. `person_images` has no return
  hint in Flask; its copy gets `-> Response`.
- **Network:** `GET /api/person/{personid}/images` asks Wikimedia:
  hand-written parity cases, `find_person_images` stubbed through
  `patch_in_route_modules`.
- **Fast loop:** `test_persons`, `test_people_aliases`,
  `test_person_images`, `test_person_shorts`, `test_person_fields`,
  `test_people_roles`, `test_peopleindex`
- **New tests:** body tests (3 routes);
  `test_person_images_path_serves_get_and_post`;
  `test_wikimedia_fetch_works_in_a_handler_thread` (stubbed
  coroutine);
  `test_image_cache_under_parallel_requests` (eight threads, one
  person, stubbed fetch: every answer complete).
- **E2E first:** `admin/person.spec.ts`, `admin/person-new.spec.ts`,
  `admin/people-new.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: people and wikimedia`

### Task 28: issues

- **Router:** `issues.py`. **Routes:** 14 (8 admin).
- **Watch:** the first upload (`request.files['file']`).
  `/api/issues/sizes` goes before `/api/issues/{issueid}`. Several
  handlers annotate untyped parameters `int`; the router says `str`.
- **Fast loop:** `test_magazines_issues`, `test_cover_uploads`,
  `test_issue_fields`, `test_admin_roundtrips`, `test_thumbnails`
- **New tests:** body tests (4 routes);
  `test_issue_cover_without_file_is_400` (`Tiedosto puuttuu`);
  `test_issue_cover_with_json_body_is_400`.
- **E2E first:** `admin/issue-new.spec.ts`, `admin/magazine.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: issues`

### Task 29: editions

- **Router:** `editions.py`. **Routes:** 15 (5 admin, 1 login, 2 self,
  1 inline).
- **Watch:** the second upload. `/api/editions/{editionid:int}/shorts`
  checks the token inside the handler, for PUT only: GET stays public,
  PUT without a token is 401, with a user token 403
  `Vain ylläpitäjä voi muokata`.
- **Fast loop:** `test_editions`, `test_editions_extra`,
  `test_editor_saves`, `test_edition_contributors`,
  `test_edition_shorts`, `test_edition_work_link`,
  `test_cover_uploads`, `test_thumbnails`, `test_userbooks`,
  `test_user_data`, `test_auth_user_data`
- **New tests:** body tests (3 routes);
  `test_edition_cover_without_file_is_400`;
  `test_edition_cover_with_json_body_is_400`;
  `test_edition_shorts_get_public_put_admin_only`, if no test pins
  all three answers yet.
- **E2E first:** `admin/edition.spec.ts`, `admin/work-new.spec.ts`
  (it checks that an uploaded cover loads), `user/ownership.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: editions`

### Task 30: wishlist

- **Router:** `wishlist.py`. **Routes:** 5 (2 self).
- **Fast loop:** `test_editions_extra`, `test_auth_user_data`,
  `test_user_data`
- **New tests:** none beyond parity.
- **E2E first:** `user/ownership.spec.ts`, `user/profile.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: wishlist`

### Task 31: kirjasampo

Before works on purpose: "How the two stacks live together" says why.

- **Router:** `kirjasampo.py`. **Routes:** 9 (8 admin).
- **Watch:** `POST /api/work/{work_id:int}/tags/import` has the shape
  of works' `/api/work/{workid}/tags/{tagid}` (PUT, DELETE), which
  comes next. One POST starts a background thread (`spawn_runner`). A
  new thread has no request context, so its `new_session()` registers
  nowhere and the runner closes its own sessions, as now.
- **Network:** `GET /api/kirjasampo/tags` and
  `GET /api/work/{work_id:int}/tags/import/preview` fetch from
  Kirjasampo: hand-written parity cases, `impl_kirjasampo.requests.get`
  stubbed as in `test_kirjasampo.py`. `spawn_runner` stays stubbed in
  the tests that start a check.
- **Fast loop:** `test_kirjasampo`, `tests/api/test_kirjasampo_check`,
  `tests/test_kirjasampo_check.py`
- **New tests:** body tests (2 routes);
  `test_check_start_spawns_one_runner` through the ASGI client, if no
  test pins it yet.
- **E2E first:** `admin/kirjasampo-import.spec.ts`,
  `admin/admin-tools.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: kirjasampo`

### Task 32: works

- **Router:** `works.py`. **Routes:** 20 (6 admin, 1 login, 1 self,
  1 optional), 4 with two methods.
- **Watch:** the largest write surface. Two public POST routes that
  only read (`/api/searchworks`, `/api/works/random/incomplete`):
  their parity cases are hand-written. `test_bookindex.py` has the
  second expired-token test. `/api/work/{workid}/tags/{tagid}`
  matches Kirjasampo's import path too. Both are FastAPI routes by
  now, and a `POST` gets past the tag route, which takes only `PUT`
  and `DELETE` (`test_tag_import_path_is_not_taken_by_the_tag_route`,
  Task 2).
- **Fast loop:** `test_works`, `test_works_extra`,
  `test_editor_saves`, `test_work_contributors`, `test_work_shorts`,
  `test_work_cover`, `test_work_similarity_api`, `test_bookindex`,
  `test_suggestions`, `test_collections`, `test_user_data`,
  `test_kirjasampo`
- **New tests:** body tests (7 routes).
- **E2E first:** `admin/work.spec.ts`, `admin/work-new.spec.ts`,
  `admin/work-card.spec.ts`, `admin/omnibus.spec.ts`,
  `admin/similar-works.spec.ts`, `admin/bookindex-new.spec.ts`,
  `user/read-status.spec.ts`, `user/suggestion.spec.ts`,
  `admin/kirjasampo-import.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: works`

### Task 33: pricing

- **Router:** `pricing.py`. **Routes:** 15 (6 admin, 2 login, 3 edition
  owner, 2 price author), 12 with `int` parameters.
- **Watch:** the edition-owner and price-author checks look up the
  database inside the dependency.
- **Network:** the Antikvaari routes and `POST /api/prices/scrape-url`
  fetch pages; `GET /api/antikvaari/search` is on `NETWORK_ROUTES`.
  Hand-written parity cases with `impl_pricing.requests.get` stubbed,
  as `test_scrapers.py` and `tests/test_pricing.py` do.
- **Fast loop:** `test_pricing_auth`, `test_pricing_api`,
  `test_user_data`, `tests/test_pricing.py`, `test_scrapers`
- **New tests:** body tests (7 routes).
- **E2E first:** `admin/pricing.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: pricing`

### Task 34: adaptations

- **Router:** `adaptations.py`. **Routes:** 17 (12 admin), 16 with
  `int` parameters, 9 use `get_json`.
- **Watch:** handlers answer 422 themselves in places (11 tests expect
  it); that is not FastAPI's validation 422. Ten of the eleven long
  lines the recipe wraps are here.
- **Network:** the Wikidata routes are admin POSTs, so their generic
  probes end at 401 and 403. If the guard showed that a GET route
  here fetches (Task 11, Step 1), it has hand-written cases.
- **Fast loop:** `test_adaptations`, `test_adaptations_owners`,
  `test_adaptations_person`
- **New tests:** body tests (9 routes), including a body sent as
  `text/plain`.
- **E2E first:** `admin/adaptation-add.spec.ts`,
  `admin/adaptation-edit.spec.ts`, `admin/adaptation-series.spec.ts`,
  `admin/adaptation-story.spec.ts`, `anon/adaptations.spec.ts`,
  `anon/person-adaptations.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: adaptations`

### Task 35: pageview

- **Router:** `pageview.py`. **Routes:** 5 (4 login, 1 public POST).
- **Watch:** `POST /api/p` is the frontend's `fetch` beacon
  (`credentials: 'omit'`). The address comes from `X-Forwarded-For`,
  then `remote_addr`. `_ua_parse` is filled lazily, per process; it
  lives in `app/impl_pageview.py` since Task 6, so both copies share
  it.
- **Network:** the beacon looks the address up at `ip-api.com`. It is
  a public write route: hand-written parity cases, with the `ip_api`
  fixture of `test_pageview.py` as the stub.
- **Fast loop:** `test_pageview`
- **New tests:** `test_beacon_from_a_browser_origin` (with `Origin`,
  no token); `test_beacon_address_from_header_then_socket`;
  body tests (1 route).
- **E2E first:** `admin/site-stats.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: pageview`

### Task 36: feedback

- **Router:** `feedback.py`. **Routes:** 11 (5 admin, 4 login,
  2 optional), 7 with `int` parameters.
- **Watch:** the third upload, with the `entry_id` form field, the
  `X-Upload-Token` header and the 413 check on `Content-Length`. Send
  limits count by `X-Real-IP`.
- **Network:** with a webhook configured, feedback is posted to
  Discord (`app/discord.py`); `.env.e2e` has none. The two public
  POST routes get hand-written parity cases, `discord.requests.post`
  stubbed as in `test_feedback.py`; the cases delete their rows.
- **Fast loop:** `test_feedback`
- **New tests** (each only if no test pins it yet):
  `test_image_over_the_limit_is_413` (`Kuva on liian suuri.`),
  `test_image_without_file_is_400` (`Kuva puuttuu.`),
  `test_image_entry_id_from_the_form`,
  `test_visitor_upload_with_token_header`; body tests (3 routes).
- **E2E first:** `anon/feedback.spec.ts`, `anon/my-feedback.spec.ts`,
  `user/feedback.spec.ts`, `user/my-feedback.spec.ts`,
  `admin/feedback-admin.spec.ts`
- [ ] The recipe.

**Commit:** `FastAPI: feedback`

### Task 37: users and login

The last port. After it FastAPI issues the tokens.

- **Routers:** `users.py` (9 routes), `login.py` (the five of
  `app/api.py`: login, refresh, register, password forgot and reset).
- **Files beyond the recipe:** `app/impl_users.py` gains
  framework-free functions that return `(body, status)`; the Flask
  functions stay beside them for the twins. Tokens come from
  `app/auth_tokens.py`.
- **Watch:** `login_user` sets `Content-Type` by hand; wrong password
  is `json.dumps` text as `text/html`. `@jwt_required(optional=True)`
  on login: an expired token in the header gets 401. Reset links are
  signed with `itsdangerous`, salt `pw-reset`: unchanged. No cookies
  (D3).
- **Network:** none in tests: `impl_email` only logs the message
  unless `MAIL_BACKEND` says otherwise. The five login routes are
  public writes, so their parity cases are hand-written.
- **Fast loop:** `test_auth`, `test_users`, `test_user_data`,
  `test_auth_user_data`, `test_password_reset`, `test_userbooks`,
  `test_http_contract`
- **New tests:**
  - `test_login_sets_no_cookie`
  - `test_login_with_expired_token_in_header` (pinned on Flask)
  - `test_tokens_from_fastapi_login_pass_flask_twins` (the parity
    probes use them; assert it explicitly once)
  - `test_refresh_with_expired_refresh_token_is_401`
  - `test_reset_link_made_before_the_port_still_works`
  - body tests (the five login routes; all read `request.json`):
    without a JSON content type and with broken JSON. Login answers
    415 and 400; pin what the other four answer.
- **E2E first:** `user/auth.spec.ts`, `user/login-renewal.spec.ts`,
  `anon/register.spec.ts`, `anon/account.spec.ts`,
  `user/profile.spec.ts`, `user/users-list.spec.ts`, then
  `npm run test:e2e:password-reset`
- [ ] The recipe.

**Commit:** `FastAPI: users and login`

**End of Phase 2.**

- [ ] `test_served_routes_match_inventory`: all 280 routes are owned by
  FastAPI.
- [ ] The parity test runs for every route; `ALLOWED_DIFFS` and
  `NONDETERMINISTIC` are read through once more by the owner.
- [ ] `npm run test:e2e` and `npm run test:e2e:password-reset`: same
  results as the baseline.
- [ ] The memory measurement of Task 12, Step 7, once more, for
  `asgi:app`; into that task's table.

---

## Phase 3: Retire Flask

Start when the checks at the end of Phase 2 pass. Production still
runs the Flask release; the deploy comes after Task 43 (D4). Since no
half-way release meets real traffic, the parity test's last run
(Task 38, Step 1) and the server tests of Task 12 carry that weight.

### Task 38: Delete the Flask twins and the parity test

**Files:**
- Delete: the 26 route modules listed in `app/__init__.py`
  (`app/api.py`, `app/api_<module>.py`; not `api_helpers.py`,
  `api_jwt.py`, `api_errors.py`, `api_schemas.py`),
  `tests/support/parity.py`, `tests/api/test_port_parity.py`
- Modify: `app/__init__.py` (no route imports), `tests/support/routes.py`
  (FastAPI only), `tests/api/test_route_auth.py` (routers only; it
  still asserts the inventory's count), `tests/support/stubs.py`
  (routers only), `tests/test_router_rules.py`
  (`test_ported_patterns_take_no_unported_request` and
  `test_ported_modules_are_frozen` go: nothing is unported, and no
  twin is left), `tests/fixtures/contract/frozen_files.json` (only
  `api_helpers.py` and `api_jwt.py` stay), `tests/conftest.py`
  (`flask_client` goes), `CLAUDE.md` (the fallback line goes)

- [ ] **Step 1:** Merge `master` one more time first ("Keeping up
  with `master`"): after this task a change to a Flask route module
  on `master` no longer merges, and has to be made in the router by
  hand. Tell the owner that this point is reached. Then run the
  parity test one last time; keep its output with the commit
  message.
- [ ] **Step 2: Before deleting.** G2 passes, so nothing but
  `app/__init__.py` imports a route module
  (`test_only_the_app_imports_route_modules`). That test reads
  imports only. A route module can also be named in a string, as in
  `patch('app.api_works.x')`: run
  `rg -n "app\.api(_[a-z]+)?\.[a-z_]" app scripts tests` and read
  every hit. On 2026-12-28 it prints nothing.
- [ ] **Step 3:** Delete. The dispatcher still sends unknown paths to
  Flask, which now answers 404 to everything.
- [ ] **Step 4:** G3 (coverage rises: the twins' unused writes are
  gone), G4, G5, G6.

From this commit `wsgi:app` starts but has no route. The fallback of
Task 12 ends here, and a router can no longer be taken out of
`ROUTERS` to hand its routes back: going back means reverting
commits.

**Commit:** `Remove the Flask route modules`

### Task 39: Schemas without flask-marshmallow

The 80 schemas (74 `ma.SQLAlchemyAutoSchema`, 6 `ma.SQLAlchemySchema`)
are only dumped.

**Files:**
- Create: `tests/fixtures/contract/schema_fields.json`,
  `tests/test_schema_fields.py`
- Modify: the schema modules (bases from `marshmallow_sqlalchemy`)

- [ ] **Step 1:** Before the change, record every schema's field names
  in dump order. `test_schema_fields_unchanged` compares.
- [ ] **Step 2:** Change the bases; remove `ma`.
- [ ] **Step 3:** G3: all 44 snapshots unchanged. G4, G5, G6.

**Commit:** `Schemas on marshmallow-sqlalchemy bases`

### Task 40: Remove the Flask app

**Files:**
- Modify: `app/__init__.py` (settings from `config.py`, chosen by
  `FLASK_ENV` as now: the variable keeps its name, so the server's
  environment does not change; a logger with the handler, format and
  level that lines 73-82 set today, so log lines look the same;
  `db`, `jwt`, `cors` and `login` go; `app` stays as a small object
  with `config` and `logger`, so the roughly 730 `app.logger` /
  `app.config` uses need no edit)
- Modify: `app/web/main.py`, `asgi.py` (no dispatcher, no a2wsgi; an
  unknown path is FastAPI's 404; `NormalizePath` reads its slash
  rules from FastAPI alone)
- Modify: `app/route_helpers.py` (no `flask.g`, no `abort`, no
  `admin_required`), `app/orm_decl.py` (no `UserMixin`, no
  `user_loader`), `app/impl_users.py` (Flask functions and
  `refresh_jwts` go), `app/identity.py`
- Delete: `wsgi.py`, `app/api_jwt.py`, `app/api_helpers.py`'s response
  builders, `app/web/dispatch.py`. `allowed_image`, `unique_filename`
  and `validate_positive_integer_id` stay in `app/api_helpers.py`:
  `impl_issues.py` and `impl_editions.py` import the first two.
- Modify: `app/impl_kirjasampo_check.py` (two docstrings say that
  `wsgi.py` starts the watcher)
- Delete: `tests/fixtures/contract/frozen_files.json`, its test and
  the `--freeze` option: no Flask file is left to follow
- Create: `tests/test_no_flask.py`
- Modify: `tests/conftest.py`, `tests/test_startup_secrets.py`,
  `tests/test_server_smoke.py`, `tests/scripts/update_snapshots.py`
  (the last and the `app` fixture set `db._app_engines`; `db` goes)
- Not changed, but they import the `app` package and must keep
  working: `scripts/adaptations_refresh.py` (the daily job),
  `compare_award_sources.py`, `convert_wikidata_adaptation_links.py`,
  `lonnrot_missing_links.py`, `make_thumbnails.py`, `movearticles.py`
  and `seed_award_import_sources.py`. None imports Flask itself;
  `make_thumbnails.py` reads `app.config`.

- [ ] **Step 1: New tests** in `tests/test_no_flask.py`
  - `test_asgi_import_loads_no_flask`: in a subprocess, after
    `import asgi`, no module named `flask*` is loaded.
  - `test_app_package_has_no_flask_imports`
  - `test_scripts_have_no_flask_imports`: the same for every
    `scripts/*.py`, by parsing. Not by importing: a script may act
    when it is imported.
  - `test_app_config_has_every_key_the_code_reads`: the key names
    read as `app.config[...]` or `app.config.get(...)` anywhere in
    `app/` and `scripts/` (collected by parsing) are all present.
    Names only: no value appears in the test or its output.
  - `test_unknown_path_is_404_with_msg`
  - `test_log_lines_keep_their_format`: a record through `app.logger`
    comes out as `<time> <level> in <module>:<function>():<line> —
    <message>`, at `info` and above.
- [ ] **Step 2:** Make the changes.
- [ ] **Step 3:** G1 on the tests that load scripts
  (`tests/test_adaptations_refresh.py`,
  `tests/test_convert_wikidata_links.py`,
  `tests/test_adaptation_sources.py`), then G2, G3, G4 (both
  browsers), G5, G6.
- [ ] **Step 4:** The next morning: the daily job ran from this
  commit without an error (`journalctl --user -u
  suomisf-adaptations`).

From this commit `wsgi.py` is gone. It stopped being a way back at
Task 38, when the routes left Flask. Production still runs the old
release.

**Commit:** `Remove the Flask application`

### Task 41: Dependencies and dead files

**Files:**
- Modify: `pyproject.toml`, `pdm.lock`: remove Flask, Flask-Login,
  Flask-Migrate, flask-marshmallow, Flask-Cors, Flask-JWT-Extended,
  a2wsgi, PyMySQL and mysql-connector-python (D7). Flask-SQLAlchemy
  and Alembic are not named there: they came with Flask-Migrate and
  leave with it. Werkzeug stays, named: password hashes,
  `secure_filename` and the compat exceptions use it. Name
  `itsdangerous` (reset links). ruff's `extend-exclude` line goes: it
  names only `old_stuff` and `alembic`.
- Delete: `Procfile`, `suomisf.py`, `suomisf.ini`, `.flaskenv`,
  `alembic/`, `alembic.ini`, `app/config.py` (D7). The settings in
  use are in `config.py` at the top level; that one stays.
- Delete: `old_stuff/` (D7): 98 tracked files, 11 MB of old import
  scripts, CSV files and generated API pages. Nothing outside it
  names it except that ruff line.
- Delete: `scripts/check-awards.py`, the only code that needs a MySQL
  driver (a one-off from the award import of 2026-07-12). It holds a
  password: read "Found on the way" first.
- Modify: `tests/test_no_flask.py`

What still points at MySQL today:

- `scripts/check-awards.py` (deleted here).
- `DATABASE_URL_TEST` in `.env` and `.env.e2e` is a MySQL address.
  Only `TestingConfig` reads it, and only when the environment has
  `TESTING`. Nothing in either repo sets that; the test suite takes
  `DATABASE_URL` from `.env.e2e`. After this task that path cannot
  connect. `config.py` is not changed here: the owner deletes or
  repoints the two lines (agents do not edit values in `.env`).
- `_log_query` in `app/impl_stats.py` prints a query with
  SQLAlchemy's MySQL dialect. That needs no driver; it stays.

- [ ] **Step 1: Check before removing.**
  - `rg -n -i "pymysql|mysql.connector|^from alembic|^import alembic"`
    over the tracked `.py` files outside `old_stuff/` finds only
    `scripts/check-awards.py` and `alembic/env.py`.
  - `rg -n "app\.config import|from app import config|from \.config"`
    finds nothing: no code imports `app/config.py`.
  - Which settings hold a MySQL address; this prints names, never
    values. Expected: only `DATABASE_URL_TEST`, in `.env` and in
    `.env.e2e`:

    ```
    .venv/bin/python -c "from dotenv import dotenv_values as d
    for f in ('.env', '.env.e2e'):
        print(f, sorted(k for k, v in d(f).items()
                        if str(v).startswith('mysql')))"
    ```
- [ ] **Step 2: New test** in `tests/test_no_flask.py`:
  `test_no_imports_of_removed_packages`: no tracked `.py` imports
  `flask*`, `a2wsgi`, `pymysql`, `mysql` or `alembic` (by parsing).
  No directory is exempt: `old_stuff/` is gone by then.
- [ ] **Step 3:** Remove, delete, re-lock.
- [ ] **Step 4: A fresh virtual environment**, in this clone, no
  worktree: `pdm venv create -n fa-clean 3.12`, then
  `pdm sync --venv fa-clean`. It holds what the lock file names and
  nothing else. G3 with it (`pdm run --venv fa-clean test-cov`):
  nothing imports a removed package. Then production's set:
  `pdm sync --venv fa-clean --prod --only-keep`, and with
  `SUOMISF_DOTENV=.env.e2e`,
  `pdm run --venv fa-clean python -c "import asgi"` imports cleanly.
  Last: `pdm venv remove -y fa-clean`.
- [ ] **Step 5: The working `.venv`**, which the timer jobs use:
  `pdm sync --clean --dry-run`, and read the list. Expected to go:
  the Flask packages, a2wsgi, Alembic with Mako, the two MySQL
  drivers. Nothing of the `similarity` group may be on it. Then
  `pdm sync --clean`.
- [ ] **Step 6:** G4, G5, G6. The next morning: the timer jobs ran
  without an error (`journalctl --user -u suomisf-adaptations`,
  `-u suomisf-similarity`).

**Commit:** `Drop Flask, Alembic, the MySQL drivers and old_stuff`

### Task 42: Backend docs and tools

**Files:**
- Modify: `CLAUDE.md` (start command, no migration section),
  `README.md`, `API_README.md`, `docs/kirjasampo-check.md` (the
  lifespan starts the watcher), `tests/TEST_DOCUMENTATION.md` (test
  infrastructure), `CHANGELOG.md` (one entry for the migration)
- Modify: `generate_api_docs.py`, `tests/scripts/endpoint_coverage.py`
  (FastAPI only)
- Create: `docs/deployment.md`: the systemd unit as it will be, the
  deploy and rollback steps from the end of this plan, the two
  settings (`SUOMISF_MAX_CONCURRENCY`, `SUOMISF_REQUEST_TIMEOUT`) and
  what the watchdog's log line means

- [ ] **Step 1:** Update; regenerate `API_ROUTES_GENERATED.md` and
  `tests/API_COVERAGE.md`: 280 routes in both.
- [ ] **Step 2:** `rg -i "flask|wsgi" --glob '*.md' .` shows only
  history (changelog, old plans).
- [ ] **Step 3:** G3, G6.

**Commit:** `Docs and tools after the FastAPI migration`

### Task 43 (frontend and wiki): docs and the FAQ text

**Files (in `~/src/suomisf-ui`):**
- Modify: `CLAUDE.md`, `docs/ADMIN_GUIDE.md` (lines on Flask and
  `wsgi:app`), `docs/api.md` (line 5), `tests/README.md`
- Modify: `src/features/faq/faq-data.tsx` (line 78 names Flask and
  links to it)
- Check: `TEST_PLAN.md` (lines 82-106 and 264 describe the E2E backend
  as Flask on `wsgi:app`): update it if it is still in use, leave it
  if it is history
- Wiki: `../suomisf-ui.wiki/SuomiSF‐ohje.md`, the sentence
  "taustajärjestelmä Pythonilla ja Flaskilla"

- [ ] **Step 1:** Change the texts to FastAPI.
- [ ] **Step 2:** `npm test`, `npx tsc --noEmit`, `npm run lint`,
  `npx playwright test tests/admin/faq-new.spec.ts`; update the E2E
  description file if that test's text changes.
- [ ] **Step 3:** Commit in suomisf-ui. Commit the wiki without
  pushing: the sentence becomes true at the deploy.

**Commit:** `Docs and FAQ: the backend is FastAPI`

---

## Deploy and rollback

One production deploy, after Task 43, when every gate passes (D4). No
commit here.

The unit's start line today (D1; one line in the file):

```
ExecStart=/home/mep/suomisf/.venv/bin/gunicorn --workers 5 \
    --bind unix:suomisf.sock -m 007 --log-level info wsgi:app
```

After the deploy. Only the worker class and the entrypoint differ:

```
ExecStart=/home/mep/suomisf/.venv/bin/gunicorn --workers 5 \
    --worker-class asgi --bind unix:suomisf.sock -m 007 \
    --log-level info asgi:app
```

systemd joins lines that end with a backslash, so this can stay as
written or go on one line. `User`, `Group`, `WorkingDirectory`, the
two `Environment` lines and the restart settings stay as they are.
`SUOMISF_MAX_CONCURRENCY` and `SUOMISF_REQUEST_TIMEOUT` stay unset:
their defaults (2 and 30) are the production values (D8, D9). nginx
does not change: same socket, same mode, same `X-Real-IP`.

**Before**

- [ ] Every task is committed and its gate passed.
- [ ] `master` is merged into the branch one last time, in both
  repos. On that commit: G3, `npm run test:e2e`,
  `npm run test:e2e:password-reset`.
- [ ] On the owner's yes the branch is merged into `master` in both
  repos and pushed (G7). Then `/security-pipeline ship .` in both;
  the owner starts the scans.
- [ ] Memory: `tests/scripts/memory_probe.py asgi:app` on the last
  commit, into the last line of Task 12's table. Compare it with the
  first line (Review Focus 14).
- [ ] On the server: note the commit that runs now (`git rev-parse
  HEAD` in `/home/mep/suomisf`) and keep a copy of the unit file.
  These two are the rollback.
- [ ] On the server: `show max_connections;` in psql. Ten requests in
  flight, each with the connections one request holds (Task 13's
  peak divided by its requests in flight), must fit with room to
  spare. If they do not, add
  `Environment="SUOMISF_MAX_CONCURRENCY=1"` to the unit.
- [ ] On the server: no setting in use is a MySQL address. This
  prints names, never values; expected `[]` or only
  `DATABASE_URL_TEST`:

  ```
  .venv/bin/python -c "from dotenv import dotenv_values as d
  print(sorted(k for k, v in d('.env').items()
               if str(v).startswith('mysql')))"
  ```

**Deploy**

1. Backend: bring `/home/mep/suomisf` to the release commit and
   install the locked packages the way the server installs them
   today. With pdm that is `pdm sync --prod --clean`; `--clean` also
   takes Flask out of the `.venv`. If feature work added SQL
   migrations since the last release, apply them before the restart;
   this plan adds none.
2. Change `ExecStart` in the unit; `sudo systemctl daemon-reload`;
   restart the service.
3. The checks below.
4. Frontend: build and publish as usual. Only the FAQ sentence
   differs. Push the wiki commit of Task 43.

**After, on the server**

- [ ] `systemctl status` of the service: active, five workers; the
  log has `ASGI server listening` once per worker.
- [ ] `ls -l /home/mep/suomisf/suomisf.sock` shows `srwxrwx---` and
  `mep www-data`.
- [ ] `curl -sI https://www.sf-bibliografia.fi:5000/api/countries`
  answers 200.
- [ ] A preflight (`curl -X OPTIONS` with `Origin` and
  `Access-Control-Request-Method: PUT`) answers 200 with the allow
  headers.
- [ ] In the browser: log in, wait for a token renewal (15 minutes) or
  force one, save a work as admin, upload a cover, send feedback with
  a picture.
- [ ] A cover image loads (nginx serves `/static/`).
- [ ] The log shows one watcher start per worker, no traceback and no
  watchdog line.
- [ ] The next day: still five workers, no watchdog line, memory as
  measured before.

**Rollback.** No schema change is in this plan, so the data needs
nothing.

1. Check out the commit noted before; install its locked packages
   the same way.
2. Put the old unit file back; `sudo systemctl daemon-reload`;
   restart the service.
3. The frontend can stay: it works with both.

**Meanwhile on `master`.** Nothing of this plan reaches `master`
before the final merge (D12), so `master` is released as always, with
today's unit, and fixes go there. Releasing the branch before the
end is not planned (D4); it would need the new unit and the whole
"Before" list.

## Frontend changes at a glance

| When | File | Change |
|---|---|---|
| Task 13 | `tests/global-setup.ts` | start `asgi:app` |
| Task 13 | `tests/README.md`, `CLAUDE.md` | start command |
| Task 14 | `src/services/auth-service.ts` | optional safety net |
| Task 43 | `src/features/faq/faq-data.tsx` | "Flask" in the FAQ |
| Task 43 | `docs/ADMIN_GUIDE.md`, `docs/api.md` | names Flask |
| Task 43 | wiki `SuomiSF‐ohje.md` | names Flask |

Not needed: any change to API calls, `VITE_API_URL`, `VITE_IMAGE_URL`
or `src/config/api-routing.ts` (its switch stays off).

## Phase 4 outline (own plan, decision D5)

Per module, each a deliberate and tested interface change where it is
one:

- Typed path and query parameters instead of `CompatRequest.args`;
  decide what a bad value answers (today: the default).
- Pydantic models for request bodies; validation errors stay
  `{"msg": ...}`.
- Response models; OpenAPI at `/api/openapi.json`; TypeScript types
  for the frontend generated from it.
- One pooled engine per process instead of an engine per
  `new_session()`; then a higher `SUOMISF_MAX_CONCURRENCY`.
- A request body size limit in the app (today only nginx limits it).
- `app.logger` / `app.config` replaced by a logger and a settings
  object ([settings][fa-settings]).

## After the tasks

- Regenerate `tests/API_COVERAGE.md` and compare with the baseline of
  Task 1: 280 routes, none unreached, coverage not lower.
- Remove the "Baseline" table's working notes; keep the numbers.
- Close or carry over everything under "Found on the way".
- Then the one deploy: "Deploy and rollback" above.

## Found on the way

Fill in while working; fix in separate commits.

- `/api/people/<person_id>/awarded` exists twice (awards with
  `<int:>`, people untyped); the people one only ever sees text ids.
- `api_pageview.py` trusts the first `X-Forwarded-For` entry, which a
  client can forge (noted in the frontend's `feedback.md`).
- Five route decorators are written `@ app.route` with a space; check
  that `generate_api_docs.py` has not been skipping them.
- `POST /api/refresh` answers 401 unless the JSON body has `username`,
  although the refresh token already says who is asking.
- `POST /api/refresh` copies `role` and `is_administrator` from the
  old refresh token into the new pair without reading the user, and
  the new refresh token lasts another 30 days. So taking admin rights
  away in the database does not reach a session that keeps
  refreshing. For the owner to decide; frozen in this plan (Task 2
  pins that the body's `username` does not choose whose tokens come
  back).
- `app/__init__.py` imports `flask_sqlalchemy`, which `pyproject.toml`
  does not name; only tests use the `db` object.
- suomisf-ui tracks a Python file, `src/config.py`, that names Flask;
  it looks like a stray copy.
- `scripts/check-awards.py` (tracked since 2026-07-12) holds a MySQL
  host, user and password as text. For the owner: if that password is
  in use anywhere, change it there first; cleaning git history is a
  separate decision. Task 41 only deletes the file.
- `DATABASE_URL_TEST` in `.env` and `.env.e2e` is a MySQL address
  that nothing uses (Task 41).
- `_log_query` in `app/impl_stats.py` prints queries in the MySQL
  dialect although the database is PostgreSQL.
- `pyproject.toml` names `psycopg2` twice, and `psycopg2-binary`.
- `old_stuff/` is not used (the owner, 2026-12-28); Task 41 deletes
  it.
- About 75 places in 23 files of `app/` build an error answer from an
  exception's text (`ResponseType(f'... {exp}', ...)`), so internal
  error text reaches the client. The owner's rule says never. Frozen
  in this plan, like every other answer; a list for afterwards.
- pyright has a config in `pyproject.toml` but is not installed in
  `.venv`, and `mypy.ini` names a plugin of SQLAlchemy 1.x. The gate
  has no type check; one would need a package (intake scan).
- `ConstraintType` and `FilterType` in `app/api.py` (lines 23-24) are
  used nowhere; they go with the file in Task 38.
- 638 ruff findings, 597 of them long lines (D11).
- `PUT /api/articles/<id>/tags/<tagid>` answers 500 when the article
  already has the tag, and when the tag does not exist: the
  database's refusal is reported as a server error. Its messages and
  those of `DELETE` carry runs of spaces, from string literals
  continued with a backslash.
- `GET /api/articles/<id>` answers 200 and `{}` for an article that
  does not exist.
- `GET /api/person/<id>/images` answers 500 for a person that does
  not exist (`AttributeError`) and for an id that is no number
  (`DataError`); neither is handled.
- `GET /api/magazines/<id>/publisher` and `/tags` are stubs that
  return `("", 0)`. Behind gunicorn a client cannot read the answer
  (curl: "Unsupported HTTP/1 subversion in response"). The frontend
  calls neither. For the owner: delete them on `master`, or answer
  501 (Task 21).
- `POST /api/edition/<id>/antikvaari/prices` says in its docstring
  that only rows whose `edition_id` matches the path are saved. The
  code does not look at a row's `edition_id`: every row with a book
  id is saved for the edition of the path.
- `tests/conftest.py`: `db_session` pushes an application context
  that stays for the rest of the session, so every later request
  would share one `g`. `auth_headers` and `user_headers` log in as
  `testadmin` and `testuser`, users the test database does not
  have. No test uses any of the three (Task 5 rewrites
  `db_session`).
- `api_workreadlist` and `api_workreadremove` (`app/api_works.py`)
  each have a branch that cannot run: `validate_positive_integer_id`
  returns a number or an error, never neither. Its messages begin
  `api_deleteowner:` whichever route asked.
- `validate_positive_integer_id` checks with `str.isdigit()`, which
  says yes to `²`; `int()` then raises. `GET /api/works/read/²`
  answers 500 (seen on the dev server too). Other places in `app/`
  pair `isdigit()` with `int()` the same way; not gone through.
- JSON of another shape than the view reads ends in an exception
  nothing catches, a 500: `POST, PUT /api/pubseries` and
  `PUT /api/tags` for anything but a complete object,
  `POST, PUT /api/works/read` for anything but an object,
  `POST /api/works/omnibus` for `null` or a number,
  `POST, PUT /api/issues/<id>/contributors` for `null`, a number or
  text. So do bytes that are not UTF-8 in the three views of
  `app/api_works.py` that read a body (`omnibus`,
  `random/incomplete`, `read`); the pubseries, tag and issue views
  above answer 400 for those. Pinned as they are in
  `tests/api/test_untested_branches.py` (Task 4).
- `POST /api/works/random/incomplete` answers 500 "Database error
  occurred" for a JSON list: the implementation catches every
  exception and calls it a database error.
- `POST /api/issues/<id>/contributors` (`PUT` is the same view)
  answers 200 "Kontribuuttorien päivitys onnistui." for an issue that
  does not exist, when the body is `[]` or `{}`.
- `tests/scripts/mint_reset_token.py` ends, for a user that does not
  exist, with a message that holds `SQLALCHEMY_DATABASE_URI` as it
  is: the test database's address with its password. For the owner
  (`app/__init__.py` hides the password when it prints the same
  address).
- `API_ROUTES_GENERATED.md` and `api_routes_summary.json` were last
  generated on 2025-07-01. Run on 2026-12-29, `generate_api_docs.py`
  rewrites them with 5,957 lines added and 631 removed, and finds
  261 routes where the inventory has 280. Task 6 moved code out of
  three route files and changed no route, so it left the two files
  alone; Task 11 corrects the generator and regenerates them.
- `tests/TEST_DOCUMENTATION.md` has no section for
  `tests/api/test_pageview.py` (13 tests), describes two of the 61
  tests of `tests/api/test_feedback.py` (since Task 6) and about half
  of `tests/api/test_change_log.py`.
- The build scan before the first push (2026-12-29) passed the
  branch's own changes and ended "fix first" for three findings that
  are older than the branch. They are in the owner's security
  report, not here. The push waits for the owner's decisions.
- suomisf-ui, `tests/admin/shortindex-new.spec.ts:72` ("Kansallisuus"
  keeps the stories...) failed once on firefox on 2026-12-29: after
  typing "Asimov" and pressing Hae the 50 rows of the search before
  were still there. Its own comment says the search rebuilds the
  form and loses a name typed before that. 5 repeats of the spec
  and a second full firefox run passed. A race in the test or in
  the form; for the owner.

## Review of 2026-12-28

The owner forwarded a review of this plan. Its six mistakes, and
where each is corrected:

| # | Mistake | Corrected in |
|---|---|---|
| 1 | works took Kirjasampo's import path | Tasks 31, 32, 11, 2 |
| 2 | `wsgi:app` promised until Task 40 | header, Tasks 12, 38, 40 |
| 3 | Task 38 deleted code that others import | Task 6 |
| 4 | `/api/roles` declared as an extra route | Tasks 8, 15 |
| 5 | no task started the watcher | Tasks 8, 12 |
| 6 | parity probes could reach websites | Tasks 3, 11, 12 |

Each was checked against the code first. Mistake 1 was reproduced
with Werkzeug's matcher: in the old order the dispatcher gave
`POST /api/work/1/tags/import` to FastAPI from Task 31 to Task 33,
where only the tag route of works matched it.

More of the same kinds, found while correcting those:

- The page-view lookup lived in a route module too, and its test
  imported it from there (Task 6).
- This plan's own server test posted a page view and feedback to a
  server outside the guard, and its memory step called every GET
  route of a real server (Task 12).
- G1 on `tests/test_adaptation_sources.py` would have run its two
  live tests (`addopts`, Task 3).
- A stub set in a Flask route module stops working the day the
  module is ported (`patch_in_route_modules`, Task 3).
- `test_route_auth.py` would have passed with nothing to check after
  Task 38 (Tasks 11, 38).
- "One editable copy" let a twin be deleted before Task 38, which
  would have ended the completeness of `wsgi:app` early. With the
  branch (D12) no twin goes before Task 38.
- Task 3 named `test_pricing_auth.py` as the example of a stubbed
  fetch. It stubs nothing; `test_scrapers.py` does.

The review's process points are decisions D10, D11 and D13. On the
branch the owner decided otherwise than the review proposed (D12),
and on 2026-12-29 the owner dropped the waiting week of D13.

## Sources

- FastAPI 0.170.0, automatic `HEAD` for `GET` routes:
  <https://github.com/fastapi/fastapi/releases/tag/0.170.0>
- FastAPI releases (0.170.1 the newest on 2026-12-29):
  <https://github.com/fastapi/fastapi/releases>
- FastAPI, including a WSGI app (a2wsgi):
  <https://fastapi.tiangolo.com/advanced/wsgi/>
- FastAPI, `def` endpoints run in a thread pool:
  <https://fastapi.tiangolo.com/async/>
- FastAPI, path parameters and their order:
  <https://fastapi.tiangolo.com/tutorial/path-params/>
- FastAPI, returning a `Response` directly:
  <https://fastapi.tiangolo.com/advanced/response-directly/>
- FastAPI, handling errors:
  <https://fastapi.tiangolo.com/tutorial/handling-errors/>
- FastAPI, request files (`python-multipart`):
  <https://fastapi.tiangolo.com/tutorial/request-files/>
- FastAPI, JWT with PyJWT:
  <https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/>
- FastAPI, CORS: <https://fastapi.tiangolo.com/tutorial/cors/>
- FastAPI, static files:
  <https://fastapi.tiangolo.com/tutorial/static-files/>
- FastAPI, lifespan events:
  <https://fastapi.tiangolo.com/advanced/events/>
- FastAPI, testing: <https://fastapi.tiangolo.com/tutorial/testing/>
- FastAPI, settings: <https://fastapi.tiangolo.com/advanced/settings/>
- FastAPI reference (`redirect_slashes`, `docs_url`):
  <https://fastapi.tiangolo.com/reference/fastapi/>
- Starlette test client (httpx2, defaults):
  <https://starlette.dev/testclient/>
- Starlette routing (convertors): <https://starlette.dev/routing/>
- Starlette's convertors, source (the patterns of `int` and `str`):
  <https://github.com/Kludex/starlette/blob/main/starlette/convertors.py>
- Starlette thread pool: <https://starlette.dev/threadpool/>
- a2wsgi (`WSGIMiddleware`, `workers`):
  <https://github.com/abersheeran/a2wsgi>
- Gunicorn ASGI worker: <https://gunicorn.org/asgi/>
- Gunicorn signals (`HUP`): <https://gunicorn.org/signals/>
- Gunicorn settings (`timeout`, `worker_connections`, `umask`,
  `--no-control-socket`): <https://gunicorn.org/reference/settings/>
- Uvicorn deployment (`uvicorn-worker`):
  <https://uvicorn.dev/deployment/>
- uvicorn-worker: <https://pypi.org/project/uvicorn-worker/>
- nginx, `proxy_http_version` (1.1 by default since 1.29.7, 1.0
  before) and `proxy_read_timeout` (60 s):
  <https://nginx.org/en/docs/http/ngx_http_proxy_module.html>
- gunicorn 26.1.0 as installed in `.venv`, read on 2026-12-28:
  `gunicorn/workers/gasgi.py` (heartbeat, signals, shutdown),
  `gunicorn/asgi/protocol.py` (connections, client address),
  `gunicorn/http/wsgi.py` (`REMOTE_ADDR` on a unix socket)
- pdm 2.28.2 as installed, `pdm venv --help` and `pdm sync --help`,
  read on 2026-12-28 (`--venv`, `--clean`, `--only-keep`)
- Werkzeug as installed in `.venv`: its URL matcher ran the
  port-order check of 2026-12-28 (280 rules, 23 steps)
- The owner's rules, read on 2026-12-28: `CLAUDE.md` of the repo,
  `~/.claude/CLAUDE.md`, `~/.claude/rules/general.md`, `python.md`
  and `typescript.md`

[fa-head]: https://github.com/fastapi/fastapi/releases/tag/0.170.0
[fa-rel]: https://github.com/fastapi/fastapi/releases
[fa-async]: https://fastapi.tiangolo.com/async/
[fa-path]: https://fastapi.tiangolo.com/tutorial/path-params/
[fa-resp]: https://fastapi.tiangolo.com/advanced/response-directly/
[fa-err]: https://fastapi.tiangolo.com/tutorial/handling-errors/
[fa-files]: https://fastapi.tiangolo.com/tutorial/request-files/
[fa-jwt]: https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/
[fa-life]: https://fastapi.tiangolo.com/advanced/events/
[fa-settings]: https://fastapi.tiangolo.com/advanced/settings/
[fa-ref]: https://fastapi.tiangolo.com/reference/fastapi/
[st-test]: https://starlette.dev/testclient/
[st-cv]: https://github.com/Kludex/starlette/blob/main/starlette/convertors.py
[st-pool]: https://starlette.dev/threadpool/
[a2wsgi]: https://github.com/abersheeran/a2wsgi
[gu-asgi]: https://gunicorn.org/asgi/
[gu-sig]: https://gunicorn.org/signals/
[gu-set]: https://gunicorn.org/reference/settings/
[uv-deploy]: https://uvicorn.dev/deployment/
[ng-proxy]: https://nginx.org/en/docs/http/ngx_http_proxy_module.html
