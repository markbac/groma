# Groma

Git-backed YAML requirements management tool for embedded and IoT product teams.

> **Groma was called reqtool** until 0.7.0 (repository `markbac/reqtool`, which now redirects here). It is named after the Roman surveyor's instrument that set out the lines everything else was built on. Install `groma-reqs`; the commands are `groma` and `req`. The old names still work for one release (see `src/groma/legacy.py`).

Requirements, principles, and TBDs live as individual YAML files in a git repository. The tool handles content hashing, semantic versioning, full validation, module reuse, and export. A FastAPI backend serves a React UI and a fully-typed REST API documented as OpenAPI 3.1.

---

## Screenshots

These show the demo repository that `req init demo` creates.

**Requirements**: the product's requirements as a tree, with the selected item open in the editor.

![Requirements tree with a functional requirement open in the editor](https://raw.githubusercontent.com/markbac/groma/main/docs/images/requirements-tree.png)

**Work board**: epics, features, stories and tasks by workflow state.

![Work board with a column for each workflow state](https://raw.githubusercontent.com/markbac/groma/main/docs/images/work-board.png)

**Roadmap**: themes, initiatives and epics with their release, progress and health.

![Roadmap with progress bars for each initiative and epic](https://raw.githubusercontent.com/markbac/groma/main/docs/images/roadmap.png)

**Workflow editor**: the states and allowed moves for each item type, with a diagram.

![Workflow editor with a state diagram and a table of states](https://raw.githubusercontent.com/markbac/groma/main/docs/images/workflow-editor.png)

---

## Quick start

```bash
# Install (Python 3.11+)
pip install groma-reqs          # from PyPI (when published)
# or from source:
pip install -e .             # then build the UI once (see the note below)

# Initialise a new repository -- choose a flavour:
mkdir my-reqs && cd my-reqs
git init

req init               # blank repo (prompts for ID and title)
req init agile         # agile types: theme/initiative/epic/feature/story/task/bug/spike
req init systems       # systems types, formal/safety-formal workflow
req init defaults      # agile + systems types, formal workflows, and pre-populated principles (by area; --principles to choose packs)
req init demo          # the Sentinel product family: 7 products, ~470 items, 5 sprints of history
```

**With the other dev tools:** [devtools-installer](https://github.com/markbac/devtools-installer) installs and updates Groma on a Windows dev PC, in WSL or in a Windows folder, together with CodeLens, techwright and the rest.

Then start it in one of the three modes below. On Windows, `scripts\run.ps1` does the setup for each mode: it makes a virtual environment, installs Groma and builds the UI the first time. After a `git pull`, run `.\scripts\update.ps1` to bring everything up to date.

## Starting Groma: the three modes

| Mode | Who uses it | Login | How work is shared |
|---|---|---|---|
| `local` | One person, on their own machine | No (this machine only) | Commit and push with git yourself |
| `server` | A team, through one central server | Yes, with roles | Everyone edits the server's copy |
| `shared-repo` | A team, each person on their own clone | No (each machine only) | **Sync** pulls and pushes through the git remote |

A repository's default is `mode` in `.groma/config.yaml` (set it with `req mode <mode>`). `req serve --mode` or `GROMA_MODE` overrides it on one machine.

### Local: one person

```bash
req serve --browser                                  # http://localhost:8765, no login
```

```powershell
.\scripts\run.ps1 -Repo C:\my-reqs -Browser
```

### Server: one central server, with logins

There is no default account, so create the first administrator before anyone logs in.

```bash
req user add alice --role admin                      # asks for a password
req serve --mode server --host 0.0.0.0               # login required; others connect to port 8765
```

```powershell
.\scripts\run.ps1 -RepoMode server -Repo C:\my-reqs   # offers to create the first administrator
```

Or run the server in Docker, with no Python or Node.js on the host:

```powershell
.\scripts\docker.ps1 -Action Build
.\scripts\docker.ps1 -Action Init -Flavour defaults -Id my-reqs -Title "My requirements"
.\scripts\docker.ps1 -Action AddUser -UserName alice -Role admin
.\scripts\docker.ps1 -Action Start
```

See [Running the server in a container](docs/USER_GUIDE.md#13-running-the-server-in-a-container). Put a reverse proxy in front for TLS.

### Shared repo: everyone on their own clone

For a new repository, `req init --mode shared-repo` (or `req init agile --mode shared-repo`, and so on) sets the mode and git's merge rules; then add the remote and push. For an existing one, one person makes shared-repo the repository's default and pushes it:

```bash
req mode shared-repo && git commit -am "Use shared-repo mode" && git push
```

Then each person, on their own machine:

```bash
git clone <remote> my-reqs && cd my-reqs
req setup                                            # once per clone: groma's git merge driver
req key init                                         # once per computer: your key for signing approvals
req serve --browser                                  # no login, this machine only
req sync                                             # pull the others' work, push yours (or ⇅ Sync in the header)
```

```powershell
.\scripts\run.ps1 -RepoMode shared-repo -Repo C:\my-reqs -Browser   # runs req setup and pulls first
```

Commits use each person's own git name and e-mail, and credentials come from their git set-up (credential helper or SSH agent).

[Working with a shared remote](docs/USER_GUIDE.md#8-working-with-a-shared-remote) covers the checks for pull requests, conflicts, signed approvals, and running a server alongside the clones.

> **Security:** `req serve` defaults to `local` mode (no login, loopback clients only)
> and refuses to bind a network address without `--auth required`. There is no default
> account. See the [User Guide](docs/USER_GUIDE.md#6-security-and-access-control).

> **Note:** The built React UI (`src/groma/ui/dist/`) is not kept in the
> repository. The release wheel and the Docker image build it for you. When you
> install from source, build it once with Node.js 18 or later, and again after
> changing files under `src/groma/ui/src/`. Until then, `req serve` shows a page
> saying how to build it. `scripts/run.ps1` and `scripts/dev.sh install` build it
> when it is missing.
> ```bash
> cd src/groma/ui && npm install && npm run build
> ```

---

## Repository layout

After `req init` your requirements repository will look like this:

```
my-reqs/
├── .groma/
│   ├── config.yaml          # Repo config (git settings, export, validation)
│   ├── enums.yaml           # Project-specific enum extensions and NFR key registry
│   ├── hierarchy.yaml       # Type system, workflow definitions, DoR/DoD templates
│   ├── help.yaml            # Custom help content (optional; falls back to defaults)
│   ├── templates.yaml       # Requirement creation templates
│   ├── custom_fields.yaml   # Custom field schema
│   ├── filter_presets/      # Saved sidebar filter combinations, one file each
│   ├── reviews/             # Review requests, one file each
│   └── keys/                # Public keys that approvals are checked with
├── requirements/            # Every requirement: stakeholder needs and system requirements
│   ├── <uid>.yaml
│   └── modules/
│       └── <module-id>/
│           ├── _module.yaml # Module manifest
│           └── <uid>.yaml   # Module requirements
├── work/
│   └── <uid>.yaml           # Themes to tasks, defects, spikes and issues
├── principles/
│   └── <uid>.yaml
├── decisions/
│   └── <uid>.yaml           # Decisions and ADRs, pending or made
├── products/
│   └── <product-id>/
│       ├── _product.yaml    # Product manifest (module refs, variants, root ordering)
│       └── _product.lock    # Lock file written by `req import`
├── comments/                # Threaded comments (outside content hash)
├── attachments/             # File attachments
└── exports/                 # Generated output (gitignore-able)
```

---

## Item types

Groma supports two complementary vocabularies that can coexist in the same repository.

### Agile planning hierarchy

| Type | Prefix | Workflow | Description |
|------|--------|----------|-------------|
| `theme` | `TH` | lightweight | Highest strategic grouping; multi-year outcome |
| `initiative` | `IN` | lightweight | Large body of work within a theme |
| `epic` | `EP` | sprint | Significant user-facing capability |
| `feature` | `FT` | sprint | Discrete piece of functionality |
| `story` | `US` | sprint | Unit of user value |
| `task` | `TK` | sprint | Concrete unit of technical work |
| `bug` | `BG` | sprint | A defect |
| `spike` | `SP` | sprint | Time-boxed investigation |

Hierarchy: `theme → initiative → epic → feature → story / task / bug / spike`

### Systems engineering types

| Type | Prefix | Workflow | Description |
|------|--------|----------|-------------|
| `stakeholder_need` | `SN` | lightweight | Top-level systems intent |
| `functional` | `FR` | formal | Capability the system shall provide |
| `performance` | `PR` | formal | Quantified speed/throughput/capacity constraint |
| `security` | `SR` | formal | Protection against threats |
| `safety` | `SAF` | safety_formal | Harm prevention constraint |
| `interface` | `IR` | formal | System boundary definition |
| `compliance` | `CR` | formal | Legal/standard/contractual obligation |
| `constraint` | `CON` | formal | Design or implementation restriction |
| `operational` | `OR` | formal | Operation/maintenance constraint |
| `physical` | `PHR` | formal | Physical/environmental constraint |

Cross-layer: agile items link to systems requirements via explicit relationship types (`satisfies`, `implements`, `traces_to`).

---

## Workflows

Five workflow types are defined in `defaults/hierarchy.yaml`. `req init` copies them, in full, to the repository's own `.groma/hierarchy.yaml`, where an administrator can change them by hand or in the workflow editor (with a diagram drawn by the server). The status buttons in the item editor ask for any data a move needs, in a pop-up that also lets you change any other field. Its `hierarchy:` rules (`allowed_children`) are applied according to `enforce: off|warn|error` (default `warn`); in `error` mode a disallowed parent returns `409 hierarchy_violation`.

| Workflow | Used by | States |
|----------|---------|--------|
| `lightweight` | theme, initiative, stakeholder_need | draft → active → done / cancelled |
| `sprint` | epic, feature, story, task, bug, spike | backlog → ready → in_progress → in_review → done |
| `formal` | functional, performance, interface, etc. | draft → in_review → reviewed → approved → deprecated (review cannot be skipped) |
| `safety_formal` | safety | Same as formal, with a transition guard on `approved` requiring ACs and `safety_classification` |

### Workflow guards

Guards are configurable pre-conditions enforced at transition time. If a guard fails, the transition returns `409 workflow_guard`. They are defined per target state in `hierarchy.yaml`:

```yaml
workflows:
  safety_formal:
    guards:
      approved:
        requires_fields: [content.description, content.rationale, safety_classification]
        requires_ac: true
        message: "Safety requirements must have description, rationale, ACs, and safety_classification."
```

A guard can also require the direct children to be closed first, so a parent cannot be marked done while its children are still open:

```yaml
workflows:
  sprint:
    guards:
      done:
        requires_children_in: [done, cancelled]
        children_enforce: warn      # off | warn | error
```

With `error` the transition is refused (`409 workflow_guard`, naming the open children). With `warn`, the default shipped for the `lightweight` and `sprint` workflows, the transition succeeds and `req validate` reports an `open_children` warning for the parent. `off` disables the check.

Use `POST /requirements/{uid}/transition` for explicit transitions, or `PUT /requirements/{uid}` (which also enforces guards when `status` changes).

---

## Fields

### Core fields

| Field | Type | Description |
|-------|------|-------------|
| `uid` | string | Immutable UUID7. Used in relationships and API calls. |
| `id` | string | Human-readable identifier (e.g. `US-042`). Auto-assigned from type prefix if omitted. |
| `title` | string | One-line summary. |
| `status` | string | Current workflow state. Initial value set from workflow `initial`. |
| `priority` | string | `critical` / `high` / `medium` / `low` |
| `req_type` | string | Item type (see table above). |
| `owner` | string | Accountable person (from `enums.yaml` `owner` list). |
| `assignee` | string | Person doing the work. Distinct from `owner`. |
| `iteration` | string | Named iteration reference (sprint name, PI, milestone). |
| `estimate` | float | Numeric effort estimate. Unit configured by `estimate_unit` in `enums.yaml`. |
| `dor_checklist` | list | Definition of Ready; `{item, checked}` pairs. Populated from `hierarchy.yaml` defaults. |
| `dod_checklist` | list | Definition of Done; same structure. |

All long-form text fields (`content.description`, `content.rationale`, `content.extended_description`, AC text, DoR/DoD labels, comment text) support Markdown, rendered server-side via `POST /render/markdown`.

### Estimate rollup

`GET /requirements/{uid}/rollup` returns the sum of all direct children's `estimate` values. The result is read-only and computed on demand. Unit is the repo-wide `estimate_unit` from `enums.yaml`.

---

## Relationships

The primary structural relationship is parent/child via `parentId`. Additional relationships are explicit typed links in the `relationships` array.

### Built-in relationship types

| Type | Direction | Description |
|------|-----------|-------------|
| `relates_to` | non-directional | Generic association |
| `depends_on` | → | This item cannot proceed until the target is complete |
| `depended_by` | ← | Computed inverse of `depends_on`; read-only |
| `satisfies` | → | Agile item satisfies a systems requirement |
| `implements` | → | Agile item implements a requirement |
| `traces_to` | → | General traceability link |
| `derived_from` | → | This item was derived from the target |
| `conflicts_with` | non-directional | This item is in tension with the target |
| `supersedes` | → | This item replaces the target |

Add or remove types in `enums.yaml` under `relationship_types`.

Cross-layer rules in `hierarchy.yaml` define which relationship types are valid between which source and target types. Violations produce a validation **warning** by default; with `enforce: error` they are validation errors and new offending relationships are rejected with `409 relationship_violation`.

### Change impact analysis

`GET /requirements/{uid}/impact` returns the transitive downstream closure: all items linked via `derived_from`, `depends_on`, `implements`, or `satisfies`, grouped by type, plus the direct upstream chain.

---

## Definition of Ready / Definition of Done

DoR and DoD checklists are `{item, checked}` lists stored on each requirement. Templates are defined per type in `hierarchy.yaml` and applied automatically on creation.

```yaml
dor:
  story:
    - item: Acceptance criteria defined
    - item: Estimate provided
    - item: Dependencies identified
```

Check items off via `PUT /requirements/{uid}` with the updated `dor_checklist` / `dod_checklist`.

---

## Kanban board

`GET /kanban` returns a column-per-state board. Columns are the union of the workflow states of the types on the board (or the filtered type's states), items with an unknown status go in `_uncolumned`, and themes and initiatives are left out unless `req_type` names them. Cards include: `uid`, `id`, `title`, `assignee`, `estimate`, `priority`, `req_type`.

Query parameters: `req_type`, `iteration`, `owner`, `assignee`.

---

## Real-time updates

Connect to `GET /ws` (WebSocket) for a live event stream. Every change to a requirement publishes exactly one event. Webhooks (configured in `.groma/config.yaml`) and automation rules receive the same events.

| Event | Sent when |
|-------|-----------|
| `requirement_created` | A requirement is created or cloned. |
| `requirement_updated` | Content changes without a status change (edit, bulk edit, acceptance criteria). |
| `requirement_deleted` | A requirement is deleted. |
| `approved` | A requirement is approved (`requirement_approved` inside automation rules). |
| `status_changed` | The status changes, by edit, bulk edit or transition. Payload has `from` and `to`. |
| `comment_added`, `attachment_added` | A comment or attachment is added. |

A failed or rejected write publishes nothing. Frame format: `{event, uid, payload}`; webhook bodies are `{event, repo_id, payload}`.

Outbound webhooks (configured in `.groma/config.yaml`) remain for external integrations.

---

## Filter presets

Save named filter combinations for the sidebar:

```
PUT  /filter-presets/{id}    {"label": "Sprint 3", "filters": {"iteration": "Sprint-3", "req_type": "story"}}
GET  /filter-presets          list all presets
DELETE /filter-presets/{id}  delete a preset
```

Presets are stored in `.groma/filter_presets.yaml`.

---

## Help system

`GET /help` returns contextual help content from `defaults/help.yaml` (or `.groma/help.yaml` if present). Use `?topic=<key>` for a specific section: `concepts`, `fields`, `workflow`, `relationships`, `estimates`, `dor_dod`, `validation`, `git_baselines`, `export`.

---

## CI badge

Add a validation badge to your README:

```markdown
![groma validated](http://localhost:8765/badge/validated)
```

`GET /badge/validated` returns a Shields.io-compatible SVG. Green = passing, yellow = warnings, red = errors. Add `?nocache=1` to force re-evaluation.

---

## CLI reference

```
req init                         Blank repo (prompts for ID and title)
req init agile                   Agile types, sprint workflow, DoR/DoD defaults
req init systems                 Systems types, formal/safety-formal workflow
req principles packs             List principle packs (add-pack AREA, place)
req init defaults                Blank repo with engineering principles pre-populated
req init demo                    Sentinel product family demo (products, delivery history, issues, decisions)

req serve                        Start API + UI at http://localhost:8765 (local mode)
req serve --auth required        Require login (needed for any non-loopback --host)
req user add <name> --role <r>   Create an account (admin | editor | viewer)
req user passwd <name>           Reset a password
req user list                    List accounts
req validate                     Full validation suite; exit 1 on errors
req verify                       Verify all content hashes; exit 1 on mismatch (--approvals: signatures too)
req key init                     Make your key for signing approvals and publish its public half (publish, list)

req new <type> --title "..."     Create an item without prompts: story, epic, bug, functional, safety ...
                                 (--parent US-001, --description, --owner, --product; see req new story --help)
req new <type>                   The same, asking for the fields
req new decision                 Record a decision that is needed (starts as Pending)
req new principle                Create a principle
req migrate                      Bring an older repository up to the current layout (safe to repeat)

req export jsx                   Export JSX viewer component
req export markdown              Export Markdown files
req export csv                   Export CSV

req import <module-id>           Import a module into a product
req baseline create <name>       Baseline the last commit (a git tag)
req baseline list                List the baselines
req baseline diff <name>         What changed since a baseline (or between two)
req diff [--since <ref>]         Show changes since a ref
req stats                        Print metrics summary
req show <id-or-uid>             Readable summary of an item (--json or --yaml for the whole record)
req history <id-or-uid>          Print git log for an artefact
req openapi [-o openapi.yaml]    Export OpenAPI specification
req gate [--product <id>]        Release-readiness gate; exit 1 on findings
req doctor                       Repository health checks; exit 1 on errors
req query '<expression>'         Query requirements, for example 'status:approved type:safety'
req test-results <junit.xml>     Set verification status from JUnit XML
req snapshot [--out <dir>]       Static read-only site for stakeholders
```

---

## API overview

All endpoints are documented at `http://localhost:8765/docs` (Swagger UI) or `http://localhost:8765/redoc`.

### Requirements

```
GET    /requirements                     List (filter by domain, status, type, owner, tag; limit/offset, total in X-Total-Count)
POST   /requirements                     Create
GET    /requirements/{uid}               Get
PUT    /requirements/{uid}               Update (enforces workflow guards on status change)
DELETE /requirements/{uid}               Soft-delete
POST   /requirements/{uid}/transition    Explicit workflow transition with guard enforcement
GET    /requirements/{uid}/impact        Transitive downstream impact closure
GET    /requirements/{uid}/rollup        Computed estimate rollup for children
GET    /requirements/{uid}/history       In-file + git history
GET    /requirements/{uid}/commits       GitHub commits linked via the push webhook
GET    /requirements/{uid}/relationships Outgoing + incoming relationship links
POST   /requirements/bulk                Bulk field update across multiple UIDs
POST   /requirements/{uid}/clone         Clone a requirement
POST   /requirements/{uid}/approve       Approve and set approval block
POST   /requirements/{uid}/commit        Stage + git commit a single requirement
POST   /requirements/{uid}/ac            Add acceptance criterion
PUT    /requirements/{uid}/ac/{ac_uid}   Update acceptance criterion
DELETE /requirements/{uid}/ac/{ac_uid}   Delete acceptance criterion
```

### Traceability, delivery and collaboration

```
GET  /requirements/{uid}/trace           Upstream, downstream and trace gaps
GET  /requirements/{uid}/lifecycle       Lifecycle stage and blockers
GET  /requirements/{uid}/summary         Strategic roll-up (themes, initiatives, epics)
GET  /requirements/{uid}/quality         Quality findings (Q001-Q006)
POST /requirements/{uid}/impact-preview  Impact of a proposed change
POST /requirements/{uid}/review-requests Request a review (GET lists them)
GET  /overview, /roadmap, /trend         Product overview, roadmap, baseline trend
GET  /gate, /doctor, /query              Release gate, health checks, query language
POST /quality/check, /duplicates/suggest Check a draft before saving
POST /test-results                       Ingest JUnit XML
GET  /baselines/field-diff               Field-level baseline diff
GET  /reviews, /notifications            Review and notification inboxes
GET  /changesets (POST, switch, diff, merge, DELETE)   Change sets as branches
GET  /snapshot.zip                       Static stakeholder snapshot
POST /modules, /modules/{id}/version, /clone, /pin; GET /modules/{id}/consumers, /update-preview
```

### Hierarchy

```
GET  /hierarchy                          Full hierarchy config
GET  /hierarchy/types                    Configured item types
GET  /hierarchy/children/{req_type}      Allowed child types
```

### Kanban

```
GET  /kanban                             Column-per-state board (filter: req_type, iteration, owner, assignee)
```

### Help

```
GET  /help                               Full help content
GET  /help?topic=<key>                   Specific help section
```

### Filter presets

```
GET    /filter-presets                   List saved presets
PUT    /filter-presets/{id}              Save or update a preset
DELETE /filter-presets/{id}              Delete a preset
```

### Other endpoints

```
GET  /requirements/tree                  Nested tree for a product
GET  /products/{id}/tree                 Product tree
GET  /kanban                             Kanban board
GET  /ws                                 WebSocket event stream
GET  /badge/validated                    Shields.io SVG badge
GET  /validate                           Full validation result
GET  /validate/{uid}                     Single artefact validation
GET  /metrics                            Repository health metrics
GET  /workflow                           Workflow config
GET  /hierarchy                          Full hierarchy config
GET  /templates                          Requirement templates
GET  /enums                              Merged enums
GET  /git/status                         Git working tree status
POST /git/commit                         Batch commit
GET  /baselines                          List baselines
POST /baselines                          Create baseline tag
GET  /baselines/{name}/diff              Diff against baseline
GET  /diff                               Requirement diff since ref
POST /render/markdown                    Render Markdown to HTML
POST /auth/login                         Obtain a token and set session cookies (public)
POST /auth/refresh                       Renew the session cookies (needs X-Groma-CSRF)
POST /auth/logout                        Clear the session cookies (needs X-Groma-CSRF)
GET  /auth/me                            Current user
GET  /auth/users                         List users (login required)
POST /auth/users                         Create a user (admin; first account from localhost)
GET  /health                             Health check
GET  /version                            Tool + schema version
```

---

## Modules

Requirements modules are self-contained sets of requirements stored outside product definitions in a top-level `modules/` directory. Multiple products can reference the same module.

```
modules/
└── comms-baseline/
    ├── _module.yaml    # Manifest: title, version, overrideable fields
    └── <uid>.yaml      # Module requirements
```

Reference a module from a product manifest:

```yaml
modules:
  - id: comms-baseline
    version: 1.2.0
    overrides:
      <uid>:
        priority: critical
```

Lock a module with `req import <module-id>` (writes `_product.lock`). Verify integrity with `GET /modules/{id}/verify`.

---

## Validation

Run offline with `req validate` (exits 1 on errors) or via `GET /validate`.

Common warnings and how to resolve them:

| Code | Resolution |
|------|-----------|
| `missing_owner` | Set `owner` to a person from `enums.yaml` |
| `missing_ac` | Add at least one acceptance criterion |
| `missing_rationale` | Fill in `content.rationale` |
| `hash_mismatch` | File edited outside Groma; run `req verify` |
| `unknown_relationship_target` | Target UID does not exist |
| `cross_layer_violation` | Relationship type not permitted between these types |
| `dor_incomplete` | DoR items not checked before transition to In Progress |
| `dod_incomplete` | DoD items not checked before transition to Done |

---

## Configuration

Server behaviour is set with `--auth` and environment variables (`GROMA_AUTH`, `GROMA_CORS_ORIGINS`, `GROMA_REPO_ROOTS`, `GROMA_DISABLE_REPO_SWITCH`); see the [User Guide](docs/USER_GUIDE.md#65-environment-variables).

`.groma/config.yaml` controls git settings, export paths, validation flags, and the fallback workflow config (used when no `hierarchy.yaml` is present).

`.groma/enums.yaml` extends the core enums and configures:

- `estimate_unit` -- repo-wide unit label for estimates (`points`, `days`, `hours`)
- `relationship_types` -- additional relationship type IDs beyond the built-in set
- `id_domain` -- maps ID prefix → type for suggestion

---

## Development

```bash
pip install -e ".[test]"
pytest tests/unit                      # in-process logic, no HTTP: seconds
pytest tests/integration               # the API through a test client: minutes
pytest tests/acceptance                # the CLI, the demo repository, the docs and CI definitions
pytest tests/e2e                       # a real browser (needs Playwright, see CONTRIBUTING)
```

The watchdog-based incremental reload tests are slow (they wait for filesystem events). Exclude with `-k "not watchdog"` during development.

## Packaging & Release Pipeline

### Installation Options

- **PyPI / Wheel Installation:**
  ```bash
  pip install groma-reqs
  ```
- **Local Wheel Distribution:**
  ```bash
  pip install dist/groma_reqs-0.10.0-py3-none-any.whl
  ```
- **Development Installation:**
  ```bash
  git clone https://github.com/markbac/groma.git
  cd groma
  pip install -e ".[test]"
  ```

### Automated Release Pipeline (`.github/workflows/release.yml`)

The repository includes an automated GitHub Actions release pipeline triggered on git tag creation (`v*.*.*`):
1. Builds Python source distribution (`.tar.gz`) and wheel (`.whl`).
2. Verifies `groma` CLI execution.
3. Automatically creates GitHub Releases with release notes.

---

## Automated GitHub Copilot Code Review

PR code reviews are configured using repository-level guidelines in [.github/copilot-instructions.md](.github/copilot-instructions.md) and an automated PR Quality Gate workflow in [.github/workflows/copilot-code-review.yml](.github/workflows/copilot-code-review.yml):

- **Architectural Rules:** Enforces FastAPI APIRouter scoping under `src/groma/routers/` and specialized stores under `src/groma/stores/`.
- **Prose Linter Checks:** Evaluates requirement descriptions against INCOSE quality standards (passive voice, vague words, escape clauses).
- **Safety & Schema Verification:** Validates ISO 26262 ASIL and DO-178C DAL classifications.

---

## Documentation Index & Sitemap

For detailed guides, literature-backed requirements engineering philosophy, and architecture specifications:

- 📖 **[User Guide & Operations Manual](docs/USER_GUIDE.md):** Complete operational guide covering CLI commands, REST endpoints, React UI workstation, workflow transitions, and module overlays.
- 🎓 **[Requirements Philosophy & Best Practices](docs/REQUIREMENTS_PHILOSOPHY.md):** Grounding in Robertson & Robertson (Volere), INCOSE standards, ISO 29148, and how `groma` enforces good requirements management.
- 🏗️ **[Architecture & Technical Specification](docs/ARCHITECTURE.md):** Comprehensive component design, data models, store locking, APIRouters, WebSocket CRDTs, and export engines.
- 🤝 **[Contributing Guidelines](CONTRIBUTING.md):** Developer environment setup, testing guidelines, and submission workflow.
