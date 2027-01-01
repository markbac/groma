# `groma` Complete User Guide & Operations Manual

This guide provides end-to-end instructions for installing, configuring, and operating **`groma`** via the Command Line Interface (CLI), REST API, and React Web Workstation.

---

## 1. Installation & Environment Setup

### 1.1 Requirements
- Python **3.11** or higher.
- Git **2.30+**.
- Optional: `vale` CLI (for external prose style linting).

### 1.2 Installation Commands

**Standard Package Installation:**
```bash
pip install groma-reqs
```

**Local Wheel Installation:**
```bash
pip install dist/groma_reqs-0.10.0-py3-none-any.whl
```

**Editable Development Installation:**
```bash
git clone https://github.com/markbac/groma.git
cd groma
pip install -e ".[test]"
```

Verify the installation:
```bash
groma --help
```

### 1.3 Running the server in a container

The shared server can run in Docker. The image runs `req serve` in server mode with login required, as a non-root user, and serves the requirements repository in the container's `/repo`. Single-user and desktop use are unchanged: run `req serve` or the executable as before.

You need Docker and the Docker Compose plugin. On Windows, use Docker Desktop or Docker Engine in WSL 2. `scripts/docker.ps1` wraps the usual commands:

```powershell
.\scripts\docker.ps1 -Action Build
.\scripts\docker.ps1 -Action Init -Flavour defaults -Id my-reqs -Title "My requirements"
.\scripts\docker.ps1 -Action AddUser -UserName admin -Role admin
.\scripts\docker.ps1 -Action Start          # http://localhost:8765
```

The same steps with Compose directly:

```bash
docker compose build
docker compose run --rm groma git init -q /repo
docker compose run --rm groma req init defaults --repo /repo --id my-reqs --title "My requirements"
docker compose run --rm -e GIT_AUTHOR_NAME=groma -e GIT_AUTHOR_EMAIL=groma@localhost \
    -e GIT_COMMITTER_NAME=groma -e GIT_COMMITTER_EMAIL=groma@localhost \
    groma sh -c 'cd /repo && git add -A && git commit -qm "Initialise requirements repository"'
docker compose run --rm groma req user add admin --role admin --repo /repo
docker compose up -d
```

**Where the repository lives.** By default `/repo` is the Docker volume `groma-repo`. To use a folder on the host, set `GROMA_REPO_DIR` (or pass `-RepoDir` to the script) every time. On Linux the folder must belong to the user the server runs as: build with `GROMA_UID` and `GROMA_GID` (or `-Uid`) set to your own IDs (`id -u`, `id -g`). To serve an existing repository, point `GROMA_REPO_DIR` at its clone and skip `Init`.

**Accounts and the signing key.** `.groma/users.yaml` and `.groma/.secret_key` are in the repository folder (git-ignored), so they are kept with it. Removing the volume (`docker compose down -v`) removes every account and signs everyone out. Back up the volume or the folder.

**Settings.** `docker-compose.yml` reads these from the environment or a `.env` file next to it:

| Variable | Default | Meaning |
|---|---|---|
| `GROMA_PORT` | `8765` | Port on the host |
| `GROMA_REPO_DIR` | the `groma-repo` volume | Host folder holding the repository |
| `GROMA_UID`, `GROMA_GID` | `1000` | User the server runs as (applied when the image is built) |
| `LOG_LEVEL` | `INFO` | Server log level |

The image sets `GROMA_DISABLE_REPO_SWITCH=1`, so users cannot switch the server to another folder in the container.

**Updating from the web page.** An admin can update a Docker install from **Settings > Updates**, which shows the running version, how many changes it is behind, and an **Update now** button. The container never updates itself, because rebuilding its own image would need control of Docker, and that is control of the whole host. Instead a small helper on the host does the update when asked:

1. Build from a git clone of Groma, for example in `src/` next to your compose file (`build: context: ./src`).
2. Mount a folder for the helper and tell the server where it is:

   ```yaml
       volumes:
         - ./updates:/updates
       environment:
         GROMA_UPDATE_DIR: /updates
   ```

3. Run the helper every minute from the host's crontab, as a user who can run `docker compose` and owns the clone:

   ```
   * * * * * /usr/bin/python3 /path/to/stack/src/scripts/update_helper.py /path/to/stack
   ```

The page can only leave a request (`update` or `check`) in `updates/request.json`. The helper runs `git pull --ff-only` in `src/` and then `docker compose up -d --build`, or just looks for news. It reports in `updates/status.json`, including a log of the last update. It also checks for news every 15 minutes on its own. Without `GROMA_UPDATE_DIR` the page says updating is not set up. Only admins see the Updates tab.

**Sync with a git remote.** For an SSH remote, put a deploy key and a `known_hosts` file in a folder and mount it read-only at `/home/groma/.ssh` (the commented line in `docker-compose.yml`). For HTTPS, use a URL with a token stored by a git credential helper in the container. Never build credentials into the image.

**Behind a reverse proxy.** Terminate TLS at the proxy and forward to port 8765. Set `FORWARDED_ALLOW_IPS` to the proxy's address so the server trusts its `X-Forwarded-*` headers. Login cookies are then marked `Secure`.

**Watching for changes.** The server notices files changed outside it (a `git pull` in the volume, an editor on the host folder). With Docker Desktop on Windows or macOS, changes made on the host side of a mounted folder are not always reported to the container. Keep the repository in the volume, or restart the server after changing files from outside.

---

## 2. Command Line Interface (CLI) Reference

`groma` (or alias `req`) provides comprehensive sub-commands:

### `groma init` — Initialise a Repository
Initialises a `.groma/` directory and creates configuration files:
```bash
groma init              # Blank repository
groma init agile        # Agile planning hierarchy (Theme/Initiative/Epic/Feature/Story)
groma init systems      # Systems engineering hierarchy (Stakeholder Need/Functional/Performance)
groma init defaults     # Combined Agile + Systems types with pre-populated principles
groma init demo         # Sentinel product family demo (see below)
groma init agile --mode shared-repo   # for people who each work in their own clone
```

`init defaults`, `init agile` and `init systems` also load engineering principles as *packs*, one per area (see section 3.9). Choose them with `--principles`:
```bash
groma init agile --principles all                    # every area
groma init agile --principles none                   # no principles
groma init systems --principles security,operations  # a list
```
Without the option, a terminal asks (the answer defaults to a set suited to the variant) and a script gets that default. An unknown area stops the command before anything is written. Later, `req principles packs` lists the packs and how many of their principles you have, `req principles add-pack <area>...` (or `all`) adds more without duplicating anything, and `req principles place` gives older principles an area and category (`req migrate` does this too).

**The demo.** `groma init demo` builds *Sentinel*, a made-up IoT product family, so every screen has something real to show. It has seven products (the environmental sensor, a Thread gateway, a cloud platform, a companion app, and Pro, Lite and Industrial variants built from shared modules), about 250 needs and systems requirements in every workflow state, three themes down to eight initiatives, 14 epics, 10 features, 74 stories, 37 tasks, defects and spikes, and 14 issues that cover every triage outcome. Five sprints (three finished, one running, one planned) and three phase gates have dated status history, so the burn-up, flow and kanban views show real movement, a few items are stuck, and one story was closed with an open task by forcing a parent and child rule with a reason. Every product breaks its requirements down several levels (need, requirement, child, grandchild), and each variant has requirements of its own as well as its modules. The three shared modules are trees too, written with placeholders such as `{{temp_accuracy}}` that each variant fills in; Industrial overrides a module field and Lite overlays a module requirement it does not fit. Safety items are classified, and reviewed and approved requirements carry verification results (mostly passed, some failed or in progress) with implementation progress to match. It also has 14 decisions (including a superseded one and a rejected one), decisions pending, accepted, rejected and superseded, some named in requirement text, around 130 principles from the packs with citations for the heatmap, comments, review requests, attachments, saved views and automation rules. In a git repository (run `git init` first) the demo also commits itself, tags the baseline `R1.0-requirements-freeze`, commits one change after it, and leaves the change set `gateway-capacity-100` open for review, so Baselines and Change sets have something to compare. Dates are relative to the day the demo is made.

### `groma serve` — Start API & Web Workstation
Launches the FastAPI backend and serves the embedded React UI workstation:
```bash
groma serve                     # Starts on http://localhost:8765
groma serve --port 8000         # Custom port
groma serve --auth required     # Require a login for every request
groma serve --host 0.0.0.0 --auth required   # Serve other machines (login mandatory)
```

By default the server runs in `local` mode: no login, but only this machine can connect. Binding any non-loopback address without `--auth required` is refused. See [section 6](#6-security-and-access-control).

### `groma user` -- Manage Accounts
No account exists until you create one. Create the first administrator, then others:
```bash
groma user add alice --role admin       # prompts for a password (minimum 8 characters)
groma user add bob --role editor
groma user passwd alice                 # reset a password
groma user list
```
Roles are `admin`, `editor` and `viewer`.

### `groma validate` — Run Validation & Prose Linter
Runs full schema, enum, hierarchy, safety, and INCOSE prose quality validation:
```bash
groma validate                  # Pretty console output (exits 1 on errors)
groma validate --strict         # Fail on warnings as well
groma validate --rules          # Also check the parent and child rules (section 4.0b); forced items are shown, not failed
```

### `groma tools` -- Check and Install Tools
```bash
groma tools                 # check git, Node.js and Vale, and install Vale if it is missing
groma tools --check         # only report
groma tools --force         # try the Vale download again after a failure
groma tools --vale-version 3.9.1
```
Vale is downloaded from its GitHub release, checked against the release's SHA-256 sums and kept in `~/.groma/tools` (set `GROMA_TOOLS_DIR` to move it), so no administrator rights are needed. After a failed download the setup scripts wait 24 hours before trying again. Python and git are required (the command exits 1 without them), Node.js is only needed to build the web UI from source, and installing it is left to you.

### `groma lint` -- Writing Check
Checks the wording of requirements, principles and decisions with the rules in `.groma/lint.yaml` (see section 4.4):
```bash
groma lint                          # list findings, exit 1 if any is a warning or worse
groma lint --fail-on error          # only errors fail the run
groma lint --fail-on never          # report only
groma lint --format json            # machine-readable
```

### `groma export` — Export Artefacts
Exports requirements to various standard formats:
```bash
groma export csv                # Export to CSV
groma export markdown           # Export Markdown files
groma export jsx                # Export a React JSX viewer component
groma export pdf                # Export a PDF specification
groma export adr                # Export decisions as ADR Markdown
```

### Requirements in an MkDocs site

The `groma` plugin for MkDocs shows the requirements as pages of your documentation site. They are made from the repository at every build, in the look of the site's own theme, so there is nothing to export or commit. Install it with `pip install "groma-reqs[mkdocs]"` and add it to `mkdocs.yml`:

```yaml
plugins:
  - search
  - groma:
      repo: ..                          # the folder that holds .groma, from the folder of mkdocs.yml
      page: reference/requirements.md   # where the page goes in the site
```

Each need is followed by the requirements under it. Each item has a fixed anchor made from its ID, so another page can link to it with `[FR-001](reference/requirements.md#fr-001)`. Work items and deleted items are left out. Requirements that are not under a need come after the needs. The page ends with a table of the requirements and their test cases, taken from the test case links on the acceptance criteria.

| Option | Default | Meaning |
|---|---|---|
| `repo` | `.` | The folder that holds `.groma` |
| `page` | `requirements.md` | The page to make |
| `title` | `Requirements` | Its heading |
| `product` | the only product | Which product to show, with its modules filled in. Needed when there are several. For more than one, list the plugin once for each, with its own `page` |
| `variant` | none | Show one variant of the product |
| `split` | `false` | `true` makes a page for each top-level item, in a folder named after `page`, and turns `page` into a list of them |
| `fields` | all of them | Any of `description`, `extended_description`, `rationale`, `acceptance_criteria`, `links`, `priority`, `verification`, `status` |
| `test_table` | `true` | The table of requirements and test cases |

`links` lists the related requirements on the same pages, then the item's other links, such as design documents and decisions. A web address becomes a link; any other reference is shown as text.

Diagram blocks in the text, such as ` ```mermaid `, are passed on as they are, and the site draws them as it does on its other pages. MkDocs on its own shows them as code, so use a theme or plugin that draws them, and `pymdownx.superfences` for diagrams inside acceptance criteria.

The build stops with a message when the folder, or a file in it, cannot be read. `mkdocs serve` rebuilds the site when a requirement, a product or a setting changes.

### `groma diff` — Inspect Git Changes
Shows requirement modifications since a specified Git commit or tag:
```bash
groma diff                      # Changes in the last commit
groma diff --since v1.0.0       # Changes since tag v1.0.0
```

### `groma gate`, `doctor`, `query`, `test-results`, `snapshot` -- Delivery Checks
These commands work on the repository files and need no server:
```bash
groma gate [--product P1]            # release-readiness gate: validation errors, pending decisions, unverified safety items, suspect links, trace gaps, uncommitted files. Exits 1 on findings
groma doctor                         # configuration, secrets hygiene, dependency, hierarchy and stray-file checks. Exits 1 on errors
groma query 'status:approved priority:high'   # query language over requirements
groma test-results junit.xml [--source ci] [--run-url URL]   # set verification status from JUnit XML (test names carry a requirement id such as FR-042)
groma snapshot [--baseline NAME] [--out snapshot]    # static read-only site for stakeholders
groma verify [--approvals]           # content hashes, and with --approvals who signed each approval
```
`gate` lists every check it made, also when it passes. It does not ask for approval or verification unless you turn that on in `.groma/config.yaml`; the result says how many requirements have each either way:

```yaml
gate:
  require_approved: true    # every requirement must be approved
  require_verified: true    # every requirement must be verified
```

`gate` is also available as a GitHub Action (`.github/actions/req-gate`) so a pull request can fail on an unready release. JUnit files containing a `DOCTYPE` or `ENTITY` declaration are rejected.

### `groma new` — Create Items, Principles and Decisions
Works for every type in the repository's `hierarchy.yaml`. With `--title` nothing is asked, so scripts, CI jobs and coding agents can use it; without it, the command asks for what is missing.
```bash
groma new story --title "Pay by card" --parent EP-001 --description "As a buyer, I want to pay by card"
groma new epic --title "Authentication" --product webshop
groma new safety --title "Cut-off" --description "The controller shall open the relay within 10 ms"
groma new decision --title "Which database?" --due 2027-02-01   # starts as Pending
groma new principle --id P-LOGGING --title "Log every failure"
groma new story                 # asks for the ID, title and planning fields
```
IDs are the next free ones unless you give `--id` (provisional ones in shared-repo mode). Other options: `--rationale`, `--owner`, `--assignee`, `--iteration`, `--estimate`, `--priority`, `--domain` and `--tag`; see `groma new story --help`. The item is written to the repository but not committed. `groma new-agile` is the old name and still works.

### `groma show` — Read One Item
```bash
groma show US-042               # readable summary: fields, text, acceptance criteria, links and children
groma show US-042 --json        # the whole record (--yaml too)
```

### `groma baseline` — Baselines
```bash
groma baseline create R1.0      # tag the last commit; refuses while items have uncommitted changes
groma baseline list             # newest first
groma baseline diff R1.0        # what changed since (add a second name to compare two baselines)
```

---

## 3. React Web Workstation User Guide

Launching `groma serve` opens the interactive web workstation in your browser (`http://localhost:8765`).

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ groma Workstation               [ Product: IoT Sensor ]  [Ctrl+K Search] │
├──────────────┬──────────────────────────────────────────────┬───────────────┤
│ TREE EXPLORER│ EDITOR & PROSE LINTER                        │ INSPECTOR     │
│ ├─ TH-001    │ Title: Battery Management System             │ Status: draft │
│ │  ├─ EP-01  │ Description: The Battery Controller shall... │ ASIL: ASIL_D  │
│ │  │  └─ US-1│ Rationale: Prevents thermal runaway...       │ Traceability: │
│ │            │ Acceptance Criteria:                         │ └─ SN-002     │
│ [Drag & Drop]│  - AC-01: Given battery voltage < 3.0V...   │ [Suspect Link]│
└──────────────┴──────────────────────────────────────────────┴───────────────┘
```

### 3.1 Multi-Level Tree Explorer View
- **Requirements > Tree** shows needs and system requirements; **Work > Backlog** shows themes → initiatives → epics → features → stories. The tree has a filter box at the top.
- **Moving around:** a click on a row selects it, and only the arrow opens or closes it. With the keyboard, Up and Down move between rows, Right opens a row or goes to its first child, Left closes it or goes to its parent, Home and End go to the first and last row, and Enter selects.
- **New item:** every way to create an item (**+ New**, add child, add sibling, quick create, a template, a board card) opens the same form: type, title and parent. Nothing is saved until **Create**, so **Cancel** leaves nothing behind. The item then opens in the editor and the tree opens to show it.
- **Add child:** use the **+** on the row (shown when you point at it or select it), or right-click and choose **+ Add child**. The form offers the types the parent allows (`GET /hierarchy/children/{type}`). Types with no allowed children (for example a task) have no **+**. **+ Add sibling** starts with the type and parent of the row you clicked.
- **Quick create:** the empty editor (nothing selected) lists every item type your repository defines in `.groma/hierarchy.yaml`, top-level types first, and opens the form with that type. Select a product first. The **From template** cards beside it do the same with a template's fields filled in, as do **Use** in **Settings > Templates** and the templates in Help. Viewers see no create buttons.
- **Move to...:** right-click a node and choose **⇄ Move to...** to pick a new parent from a searchable list (or **(top level)** for no parent). Only parents the hierarchy allows can be chosen: the others are greyed out, and hovering shows why (for example "A story cannot go under a theme"). It works with the keyboard and screen readers.
- **Drag and drop:** drag a node onto the parent you want, or onto the empty part of the tree to make it a top-level item. The target is outlined green when the move is allowed and red when it is not. Moving an item onto itself or one of its own descendants is refused with a message (the server also refuses it with `409 parent_cycle`). Unsaved changes to the item must be saved or discarded first. If a loop already exists in the files, validation reports `parent_cycle` and the tree shows each item once.

#### Suspect links

Saving a change to a requirement marks every relationship that points at it as *suspect* in the items that depend on it. Suspect links show as a warning count (`⚠ n`) on the tree node and as a `⚠ suspect` tag on the relationship row in the editor's Relations tab. The flag spreads transitively: if A changes, items that depend on A are flagged, and so are items that depend on those. Each newly flagged item gets a history entry ("Link to A became suspect") but no version bump, and the flag is not part of the content hash, so it never triggers `hash_mismatch` or makes an approval stale. Use **Review** to open the linked item, and **Clear suspect** once you have checked that the dependant is still correct. `req validate` warns (`suspect_link`) for approved items that still have suspect links, and `GET /metrics` reports `totals.suspect_links`.

### 3.2 Bulk update
- Access via **Bulk edit** on the Requirements or Work page (editors and administrators).
- Select several requirements and set a field on all of them in one commit.

### 3.3 Traceability grid and matrix
- Access via **Insights > Traceability**. It counts requirements, as Overview does, not work items. It has four tabs.
- **Requirements × links** is the grid. Pick what runs across the top (**Tests**, **Modules** or **Decisions**), tick **Only requirements with no link** to list the gaps, page through long lists, and use **Download CSV** to take the grid away. A cell is ticked when the requirement is linked and the tooltip gives the state of what it is linked to. A requirement with no link carries a red **no link** tag. Only the 40 most used columns are drawn, and the header says how many were left out. `GET /traceability/grid` returns the same data (`columns`, `gaps`, `offset`, `limit`, `format=csv`).
- **Requirements × teams** is the older matrix of the `Allocated To` teams.
- **Coverage by type** pairs two item types and lists which items of the first have one of the second.
- **Gaps** lists what has no link.
- Tests are the test-case links on an item's acceptance criteria. Modules are its `Allocated To` list. Decisions are the decisions that name it in their affected requirements.

### 3.3a Views
**Insights > Views** draws the work in seven ways. Each picture has a table or text form beside it, and every item in it opens in the editor when clicked.
- **Hierarchy:** the tree of items with their status colour. Filter by type and by status (parents of matches are kept so the shape stays readable), collapse or expand all, and see "Showing N of M" when a very large tree is cut at 400 items.
- **Type structure:** which type may sit under which (the rules in `hierarchy.yaml`) as a diagram. **Export Mermaid**, **Save SVG** and **Save PNG** take it away.
- **Status map:** a treemap of the hierarchy, requirements and work items together, each box sized by the items at or below it and striped by status or by verification state. **Show table** gives the same numbers as a table, and the legend names every colour.
- **Impact:** everything within one to three hops of an item: parent, children, linked items both ways, the decisions that affect it and the modules it is allocated to. It opens on the item you have selected. Filter by type; at most 60 items are drawn, nearest first, and a table lists them.
- **Flow:** for each workflow, how many items sit in each state, their average and longest time there, and the ones stuck longer than 14 days. Change the limit on the page, or in `.groma/hierarchy.yaml`:

```yaml
flow:
  stuck_days: 14          # default for every state
  states:
    in_review: 5          # a shorter limit for one state
```

  Time in a state comes from the move recorded in the item's history (`status_from`, `status_to`); items moved before this was recorded count from when they were created. An item that has children (an epic waiting on its stories, say) is a container and is never counted as stuck.
- **Burn-up:** for one iteration, the scope and the work done over time, in the repository's estimate unit (an item with no estimate counts as one). Scope is dated by when each item was created or the iteration started, because the tool does not record when an item was assigned to an iteration.
- **Decision ageing:** pending decisions, those blocking the most items first, with their age and the items they block.
- **Principles** (on **Principles > Where cited**): a heatmap of area and category against how many requirements cite each principle. Dashed boxes are principles nothing cites; a list shows the requirements that cite none.

The same data is served by `GET /views/hierarchy`, `/views/type-structure`, `/views/coverage`, `/views/impact/{uid}`, `/views/flow`, `/views/burnup/{iteration}`, `/views/decisions` and `/views/principles`.

### 3.3b Finding your way: the menu and the pages
The menu on the left has six areas. Each is a page with tabs, and the page you are on is in the address, so **Back**, bookmarks, reload and shared links all work (for example `#/work/backlog?item=<uid>&tab=relations`). The menu collapses to icons (remembered), shows icons only in a narrower window, and below 900 px wide opens from the **☰** button in the header.

| Area | Tabs | Holds |
|---|---|---|
| **Requirements** | Tree, Query, Modules, Baselines, Change sets; **Check** menu: Writing check, Duplicates | Stakeholder needs and system requirements, including module requirements. **Validate**, **Export**, **Import** and **Bulk edit** are on the page. |
| **Work** | Issues, Backlog, Tree, Board, Roadmap, Iterations | Issues until triage, then themes, initiatives, epics, features, stories, tasks, defects and spikes |
| **Decisions** | One list (Pending, Accepted, Rejected, Superseded) | Decisions and ADRs. The options and the ATAM analysis are in the decision itself, and **Export ADRs** is above the list. |
| **Principles** | Library, Where cited | Principles |
| **Insights** | Overview (status, quality gaps, trend), Release gate, Traceability (with coverage by type), Test results, Health, Views, Diagrams | Figures across all of the above |
| **Settings** | Workflows, Custom fields, Vocabularies, Templates, Automation, Webhooks, Writing check, Repository | Configuration. Custom fields, Vocabularies and Templates appear for roles that may manage configuration, Webhooks and Repository for administrators. |

The header holds only what every page needs: the product, search (`Ctrl+K`, which also finds pages such as "Settings: templates"), git status and **Sync**, **Inbox**, theme, help and your account. The product you choose is remembered for each repository; one in the address wins. Where a page has no editor of its own, a selected item opens in the editor on the right. Quick tasks (Validate, Export, Import, Bulk edit, Inbox, Help, Login) open in a drawer on the right; Escape closes it.

**Work > Backlog** lists the work items as a tree under their themes, epics and features, with type, status, points, assignee, iteration, how many requirements each one satisfies or implements (a story, task or feature with none is flagged) and the progress of each parent. Filter by type, status, iteration (including **Not planned**), assignee or text. Drag an item onto the middle of another to move it under it (the parent and child rules apply), or between two items with the same parent to reorder; the order is kept as `rank` in the files. **Work > Tree** shows the same hierarchy as a tree with the editor beside it, with the tree's own gestures (add child, add sibling, drag onto a new parent). The board (**Work > Board**) shows work items only, never requirements or untriaged issues.

### 3.4 Side-by-Side Version Diff Inspector & Command Palette (`Ctrl+K`)
- **Command Palette:** Press `Ctrl+K` (or `Cmd+K`) anywhere in the application to instantly search requirements, trigger action shortcuts, or switch products.
- **Diff Inspector:** Compare historical git versions side-by-side with color-coded diff highlighting.

### 3.5 Release Roadmap & Kanban Board
- **Roadmap:** **Work > Roadmap** has a **List** (Theme, Initiative, Epic with progress and health) and a **Board**. The board has one lane per theme and one column per target release (or per iteration, from the **Columns** menu), with an **unplanned** column for items with no release. Each card shows its progress. Editors and administrators drag a card to another column, or use the menu on the card, to set its release or iteration; viewers see the board read-only. Dependencies (`depends_on`) between themes and initiatives are listed under the board and the longest chain is marked.
- **Kanban:** **Work > Board**. Work items only, in workflow order with Cancelled last. Columns are workflow states (pick a type to see that type's own workflow). Cards show their parent, what they wait on (⛔), how many children are still open, and a **⚠ rule** marker when they break a parent and child rule.
- Drag a card to another column, or use the **Move to** menu on the card (keyboard users: Tab to the card, then the menu). A move that needs something the item lacks, or that a rule comments on, opens the same pop-up as the editor so you can fill it in, force it with a reason where your role allows it, or accept suggested moves for the parent. Cancelling leaves the board as it was.
- Viewers see the board but cannot drag, move or create. **+ New** creates an item of the chosen type through the same path as quick create. The iteration and person filters are lists taken from the repository.
- See 3.8 for how columns are chosen.

#### Paging
`GET /requirements` accepts `limit` (1 to 10000) and `offset`, sorted by ID, and always returns the number of matching items in the `X-Total-Count` response header. Without `limit` it returns everything, as before. **Insights > Overview** reads its figures from `GET /overview`, `GET /metrics` and `GET /trend`, and each figure is shown once.

### 3.6 Robustness and panels
- **Duplicate Detector** (**Requirements > Duplicates** (from the **Check** menu)) lists likely duplicate pairs with both IDs, both titles and the similarity score. Click either side to open that requirement.
- **Iteration metrics** (`GET /iterations/{id}/metrics`) count the requirements whose **Iteration** field equals the iteration's id or title (deleted ones are excluded), so assigning an item changes the totals. Each item counts as done, in progress, not started or cancelled from its own workflow, and the completion percentage leaves cancelled items out. The older `iteration_id` field was removed; existing files that have it are read as `iteration`.
- **A new repository has no iterations.** Make the first one on the Work > Iterations page. An end date before the start date is refused.
- **Iterations** created without a methodology (for example through the API or CLI) are shown and returned as `scrum`.
- If a panel hits an unexpected error it is closed and a dismissable message shows the error. If the whole interface fails, a **Try again / Reload** screen is shown instead of a blank page.

### 3.7 Export and Templates
- **Export** (on the Requirements and Insights pages) offers CSV, Markdown, a React component (JSX), ReqIF 1.2, PDF and the Audit Package. PDF downloads the whole specification (or one product if you enter its id) as `specification.pdf`, the same document as `GET`/`POST /export/pdf`.
- **PDF details:** the PDF embeds DejaVu Sans, so Latin, Greek, Cyrillic and many technical symbols print correctly. The cover shows the **Source Revision**: the Git commit it was generated from, whether the working tree was `clean` or had `uncommitted changes`, and any `baseline/*` tag on that commit. The table of contents has page numbers and the PDF has an outline. The running header and the footer (for example the classification label) are set in `.groma/config.yaml`:

```yaml
export:
  pdf:
    header_text: "ACME Product Specification"
    footer_text: "ACME RESTRICTED"
    fallback_font: /usr/share/fonts/truetype/wqy/wqy-microhei.ttc   # for Chinese, Japanese and Korean text
```

  Chinese, Japanese and Korean text needs a TrueType font with glyph outlines: set `fallback_font` to a `.ttf` or `.ttc` file, or install one that is found automatically (WenQuanYi, Droid Sans Fallback, Arial Unicode, Microsoft YaHei and SimSun are tried). Noto Sans CJK in its usual OpenType (CFF) form cannot be embedded and is skipped with a warning; without a usable font those characters are not drawn.
- **Templates:** open **Settings > Templates** to view and manage the requirement templates used by the empty editor and the **+ New** button.

#### Progress and estimate rollups
- **Progress** (`GET /requirements/{uid}/progress`) is measured over the leaf items beneath a parent. The parent itself and any `cancelled` items are left out. An item counts as done when it is in a terminal state of its own type's workflow (for example `done`), so `active` does not count. Progress is weighted by estimate when the leaves have estimates, otherwise by item count.
- **Estimate rollup** (`GET /requirements/{uid}/rollup`) is the sum of the estimates of all leaf descendants, at any depth, excluding cancelled items. A parent's own estimate is never added, so nothing is double counted.

### 3.9 Principles by area and category
Principles are grouped in two levels: an **area** (Architecture) and a **category** inside it (Security), shown under **Principles > Library** as Area > Category > Principle with counts. Everything starts collapsed; opening a principle opens its own area and category. Search and the status filter open every group that matches.

- **Default areas:** Business, Product, Architecture, Software engineering, Hardware and firmware, Security, Data and privacy, Delivery and process, Operations and support, and Safety and quality. Each has several categories (for example Architecture has Structure and layering, Integration and interfaces, Data, Security, Resilience and availability, Performance and scalability, Observability, and Evolution and technical debt), and about 195 principles in all, each with a statement, a rationale and usually its implications. **Architecture > Security** holds design-level principles (defence in depth, least privilege, trust boundaries, secure defaults, threat modelling). The **Security** area holds engineering practice: credentials, cryptography, supply chain, secure development and vulnerability handling.
- **Add default principles:** administrators use **+ Defaults** to add packs. The dialog shows how many of each pack's principles the repository already has. Principles already present, including ones you deleted, are never added again, so adding a pack twice is safe.
- **Move a principle:** change **Area** and **Category** in the editor, or drag its row onto another category. **+** beside a category creates a principle there.
- **Your own areas and categories:** the list of areas and categories (the *vocabulary*) is `principle_areas` in `.groma/enums.yaml`. In the editor, administrators can add a category with **+ New category**. A repository with no `principle_areas` uses the default list. Values that are not in the list still work and are shown, and `req validate` warns (`unknown_principle_area`, `unknown_principle_category`).
- **IDs:** new principles get `P-<AREA>-<CATEGORY>-<SLUG>` (for example `P-ARCH-SEC-USE-MTLS`). Existing ids never change.
- **Older repositories:** principles that only have the old `domain` still load, and are shown under the area and category worked out from their id (if they came from the defaults) or their domain (`security` becomes Architecture > Security, `firmware` becomes Hardware and firmware, `comms` becomes Architecture > Integration, and so on). `req migrate` stores the result, adds the vocabulary to `enums.yaml`, and can be run again safely.
- **API:** `GET /principles?area=&category=&status=&q=`, `GET /principles/areas` (areas and categories with counts), `GET /principles/packs`, `POST /principles/packs/{area}`, `GET` and `PUT /principles/vocabulary`. Adding packs and changing the vocabulary are administrator actions.
- **Export:** the Markdown export groups `principles.md` by area, then category.
- Viewers see the tree and the principle read-only.

### 3.8 Insight Panels, Reviews and Change Sets
- **Editor, Insight tab:** trace (upstream, downstream and gaps), lifecycle stage and blockers, quality findings and impact. A status strip under the validation bar summarises the same. Saving a change shows an **impact preview** to confirm first.
- **Insights > Overview** and **Work > Roadmap**: per-product readiness and a Now/Next/Later view. Themes, initiatives and epics show a progress bar in the tree, and `GET /requirements/{uid}/summary` gives a strategic roll-up.
- **Kanban:** columns are the union of the workflow states of the types shown, and items whose status matches no column go to an **Uncolumned** lane. Themes and initiatives are left off the default board (they have the Roadmap); choose that type explicitly to see them.
- **Modules** (**Requirements > Modules**): create, version, clone, pin, consumers, verification and update preview. On a module's page, **+ New requirement** writes one in the module and **Move requirements here** moves existing ones, with everything under them; products that showed them include the module from then on. A module from a remote is filled at its source. The API is `POST /modules/{id}/requirements`, with `uids` to move or the fields of a new requirement.
- **Query:** a query box with saved views, which are kept in the repository.
- **Reviews and approvals:** request a review from the editor (`POST /requirements/{uid}/review-requests`). Approving with a stale `content_hash` returns `409 stale_content`. The **Inbox** lists review requests and `@mentions`; per-user notification preferences are `/notifications/preferences/{user}`.
- **Change sets:** a change set is a `changeset/*` branch. Start, switch, review and merge under **Requirements > Change sets** (`/changesets`). A name may have spaces; they become dashes. While you are in one, the header shows its name, and a click opens its review. **Merge** asks who reviewed it. A merged change set is marked and can be deleted.
- **Version step:** both commit dialogs choose the step that fits the change and say why: **PATCH** for wording and details such as title, owner or links, **MINOR** for acceptance criteria, rationale or other content, **MAJOR** when the statement itself changed. Pick another if you disagree. `POST /git/version-step` gives the same answer.
- **Baselines:** the Baselines panel shows field-level differences (`GET /baselines/field-diff`) and `GET /trend` charts readiness between baselines.
- **Audit package:** **Export > Audit Package** can be limited by product, module or selected items (`scope`, `product`, `module`, `uids`, `include`).
- **Webhook formats:** a webhook can send `json`, `slack` or `teams` payloads. Webhooks need a server: in shared-repo mode they are not sent and the Webhooks tab is hidden, because they would announce changes that have not been pushed yet. `groma doctor` warns if some are configured.

---

## 4. Workflows, State Transitions & Checklists

Requirements follow configurable workflow state transitions:

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> in_review: Submit for Review (DoR Check)
    in_review --> approved: Approve (AC & Rationale Required)
    in_review --> draft: Request Changes
    approved --> in_progress: Start Work
    in_progress --> done: Complete Work (DoD Check)
    done --> [*]
```

The editor shows the workflow of the item's own type (for example Themes, Initiatives and Stakeholder Needs use `draft -> active -> done`; sprint types use `backlog -> ready -> in_progress -> ...`), exactly as the server enforces it. Open sprint states can be moved to `cancelled`. `req validate` checks each workflow definition and warns about states that are unreachable, dead ends, or transitions to undefined states.

- **Definition of Ready (DoR):** Enforces mandatory checklist items (e.g. rationale present, acceptance criteria written) before transitioning to `in_review`.
- **Definition of Done (DoD):** Enforces verification completion checklist items before transitioning to `done`.

#### Closing a parent with open children

The `done` transition of the `lightweight` (theme, initiative) and `sprint` (epic, feature, story, task, bug, spike) workflows has a guard `requires_children_in: [done, cancelled]`. By default (`children_enforce: warn`) a parent can still be closed, and `req validate` warns (`open_children`) about it. Set `children_enforce: error` in `hierarchy.yaml` to refuse the transition with `409 workflow_guard` listing the open children, or `off` to switch the check off. Only direct, non-deleted children are checked.

#### Review cannot be skipped

In the `formal` workflow (functional, performance, security, interface, compliance, constraint, operational and physical requirements) a draft moves to `in_review` and then `reviewed` before it can be approved. `draft -> approved` is no longer a transition (`safety_formal` already worked this way), so `POST /requirements/{uid}/approve` on a draft answers `409 workflow_guard`. A repository that wants the shortcut back can add `approved` to `draft` in its own `hierarchy.yaml`.

#### Readiness and done checklists

Every type has a Definition of Ready or Done where it makes sense, including themes, initiatives and features, and the systems types. Items marked `advisory: true` in `hierarchy.yaml` (for example "Linked to at least one stakeholder need" on a theme) are shown in the checklist but do not block anything.

#### Strategic fields

Themes and initiatives show a **Strategic Fields** section in the editor: outcome, success measures, time horizon (`now`, `next`, `later`), target release, business value and risks. The values are stored under `custom_fields`, are included in Markdown exports and can be picked in CSV exports as `custom_fields.outcome` and so on. The field list comes from `type_fields` in `hierarchy.yaml`, so a repository can change it or add the same for other types.

#### Decisions

A decision is **Pending** until it is made, then **Accepted**, **Rejected** or **Superseded**. A question that needs an answer is simply a pending decision: there is no separate open-question or TBD kind. Pending is stored as `status: proposed`.

**Decisions** in the menu lists decisions by status, with Pending first. **+ New decision** asks what has to be decided and creates a pending decision, numbered `DEC-001`, `DEC-002` and so on. Each one records what has to be decided, the impact, the owner, when it is needed by, the options, and the requirements waiting on it. Options are written one per line, `name | + pros; ... | - cons; ...`, and **ATAM analysis** adds quality attributes, sensitivity points, trade-offs and risks. **Accept decision** asks for the decision text (required), the rationale, the chosen option and an optional linked decision or ADR, and records who accepted it and when (the logged-in user, or the name supplied in local mode). **Reject** records the reason. `POST /decisions/{uid}/accept` and `POST /decisions/{uid}/reject` do the same.

**Decisions in requirement text.** Write `[DEC-012]` in a requirement to name a decision. The editor shows each one as a chip: amber while pending, green with a tick once accepted, struck through when rejected or superseded, with the decision on hover. The text is never changed for you, because that would change an approved requirement's content without a review. Instead, when a decision is accepted, every requirement that links to it or names it gets an advisory note, **Decision accepted: check the wording** (quality code `Q007`), and its owner gets an inbox notification. The editor offers **Insert decision text**, an ordinary edit that you save and commit, or **Wording is fine**, which clears the note and records that in the history (`POST /requirements/{uid}/decision-wording`).

**Approval gate.** To refuse approval of a requirement that links to a pending decision, set `validation.block_approval_on_pending_decisions: true` in `config.yaml`; approval then answers `409 pending_decision` listing the decisions. Without it, an approved requirement that links to a pending decision gets the `pending_decision_on_approved` warning. The gate lifts as soon as the decision is accepted.

**Repositories from before this change.** Run `req migrate`. It moves a legacy `tbds/` folder into `decisions/`, turns every `type: tbd` record into a decision with a `DEC-nnn` id (open and in-progress questions become Pending, resolved ones Accepted), and folds a resolved question that became a decision into that decision. The old id is kept as an alias, so `[TBD-002]` markers, `?type=tbd` links and requirement links still resolve; requirement links of type `tbd` become `decision`. It is safe to run twice. Until you migrate, old records still load and validation warns `legacy_tbd`. The old names keep working for one release: `/tbds` (now listing and creating pending decisions), `POST .../resolve` (now the same as accept), `req new tbd`, and the settings `block_approval_on_open_tbds` and `warn_on_open_tbds_in_approved`.

### 4.0 Where workflows live and how to edit them

`req init` copies the workflows into the repository as `.groma/hierarchy.yaml`, written out in full: every state, the states each one can move to, and every guard setting (`requires_fields`, `requires_ac`, `requires_children_in`, `children_enforce`, `message`). From then on the repository owns them, and an older repository gets the file from `req migrate`. You can edit the file by hand or use the workflow editor.

**Workflow editor** (**Settings > Workflows**, administrators only; other roles can look but not change):

1. Pick a workflow, or create a new one or a copy of an existing one. A workflow in use by an item type cannot be deleted.
2. Add states, set labels and colours, mark end states and choose the start state. Ids are lower case letters, digits and underscores.
3. Tick the moves allowed in the table (row: from, column: to).
4. Open a state under "What a move into each state needs" to require fields, acceptance criteria, or that children are already in certain states (and whether that only warns, blocks, or is off).
5. The diagram above redraws as you edit. It is drawn by the server. Errors (an unreachable state, a move to a state that does not exist) stop **Save**, and warnings (items whose status the new workflow no longer has) are shown.
6. **Which workflow each item type uses** changes the type's workflow at once.

The workflow in `.groma/config.yaml` stays as the fallback for item types with no workflow of their own (**Settings > Workflows**, then **Edit the fallback workflow**).

### 4.0a Moving an item on

The status buttons in the item editor move the item to the next state. If the move needs data the item does not have yet, a pop-up asks for it: the needed fields are highlighted and **Change other fields** shows every other field (title, description, rationale, owner, priority, tags and the rest) in case you want to change any of them on the way. **Apply to draft** stages the change and **Apply and save** writes it. A move that needs nothing happens at once. The server applies the same rules, so the same changes can be sent in one `PUT /requirements/{uid}`.

### 4.0c Issues and triage

Not everything reported as wrong is a defect. An **Issue** is a report: "something looks wrong". It stays an issue until triage decides what it is, then it either becomes work or is closed with a reason. (The **Bug** type is labelled **Defect** everywhere; its id stays `bug`, so existing items and exports do not change.)

Issues live on **Work > Issues**, in queues: **New**, **In triage**, **Needs info**, **Rejected** and **Converted**. The **Work** entry in the menu shows how many are waiting. Issues use the `triage` workflow:

```mermaid
stateDiagram-v2
    [*] --> reported
    reported --> in_triage
    in_triage --> needs_info
    needs_info --> in_triage
    in_triage --> user_error
    in_triage --> duplicate
    in_triage --> not_reproducible
    in_triage --> wont_do
    in_triage --> closed
    in_triage --> Converted: defect, feature or story
```

| Decision | What happens | It asks for |
|---|---|---|
| **Make it a defect** | The issue becomes a defect: the same record, with a new `BG-` id and the defect workflow | Optionally the requirement it breaks, a parent and the priority |
| **Make it a feature or story** | The issue becomes that work item | Optionally the requirement it satisfies or changes, and a parent |
| **Reject: user error** | Working as designed | A triage note saying what to do instead |
| **Reject: duplicate** | The same as another issue | **Duplicate of** (the other issue's id) |
| **Reject: not reproducible** | Could not see it happen | A triage note saying what was tried |
| **Reject: won't do** | A fair report we will not act on | A triage note saying why |
| **Needs info** | Waiting for the reporter | A triage note saying what is needed |

**Start triage** makes the person triaging the owner (an assignee is required to triage). Converting keeps the uid, so comments, attachments, links and history stay with the item; its history says when it was converted and by whom, and the old `ISS-` id is kept as an alias that still opens it. A converted defect is linked to the requirement it breaks (`traces_to`), and a story or feature to the one it serves (`satisfies`). `POST /requirements/{uid}/triage` with `outcome` (`start`, `needs_info`, `rejected` with a `reason`, `defect`, `feature` or `story`), `note`, `parent`, `link` and `priority` does the same from scripts. A rejected issue can be reopened with **In triage**. The issue form has fields for what was seen and expected, steps, version and environment (**Issue Report** in the template list pre-fills them).

**Repositories from before this change.** The old flow raised a separate item (`POST /requirements/{uid}/raise`, now deprecated) and kept work states such as `fixing` on the issue. `req migrate` closes an issue that already raised a work item and points it at that item (`converted_to`), and converts the rest in place. A repository keeps its own `triage` workflow in `hierarchy.yaml`; new repositories get the simpler one above.

### 4.0b Parent and child rules

Status moves can be checked against the item's family and can move the family for you. The rules live under `rules:` in `.groma/hierarchy.yaml` and are edited in **Settings > Workflows**, under **Parent and child rules** (administrators; everyone else can read them). A repository made with `req init` starts with the defaults below. A repository made earlier gets the same rules, all switched off, from `req migrate`, so nothing changes until an administrator turns them on.

| Kind | Does | Modes |
|---|---|---|
| `up` | Stops (or warns about) a move into some states while the parent or an ancestor is in others, for example no work can start under a cancelled epic | `off`, `warn`, `error` |
| `down` | Stops (or warns about) a move into some states until the children or all descendants are in allowed states, for example a feature cannot close while stories are open | `off`, `warn`, `error` |
| `start` | When a child starts, moves a parent that has not started | `off`, `suggest`, `auto` |
| `complete` | When every child is finished, finishes the parent | `off`, `suggest`, `auto` |
| `reopen` | When a child is reopened or a new open child is added, reopens a finished parent | `off`, `suggest`, `auto` |
| `cancel` | When a parent is cancelled, cancels its open children | `off`, `suggest`, `auto` |

Each rule has a **scope**: `parent` or `ancestors` (grandparent and above) for `up`, `start` and `reopen`, `children` or `descendants` (grandchildren and below) for `down`, `complete` and `cancel`. **Levels** limits how far it looks, and *parent types* and *child types* (in the file) narrow the item types it applies to. States are written as state ids or as tokens that work in any workflow: `@initial`, `@started`, `@terminal`, `@done` and `@cancelled`. A rule that names a state or type the repository does not have is refused when you save, and `req validate --rules` reports it.

A message names the item in the way and how far away it is, for example "epic EP-12, two levels up, is 'cancelled'".

**Roll-up** goes through the same workflow, guards and required fields as a manual move. In `auto` mode the moves are made at once, they repeat up the chain (story, feature, epic, initiative, theme), and they appear in each item's history with the rule as the author. In `suggest` mode the move pop-up lists them with a tick box when it opens anyway, and the editor and the Kanban board offer them in a dialog right after the save or drop. If a parent cannot move (a required field is empty, or its workflow has no such move), the child still saves and you are told which item did not move and why. An item that was forced into its state is left alone by roll-up unless the rule has `reapply: true`. Moves made through a bulk update are checked and rolled up too, but a bulk update cannot force.

**Forcing a move.** A rule in `error` mode can be forced by a person the rule allows. The move pop-up (and the Kanban board, when a drop is refused) shows the blocking rule and a **Force anyway** box that needs a reason. The reason, the person, the rules and the time are saved on the item and in its history. `override` is `editor` (editors and admins; the default), `admin` or `none`, set for the whole repository and per rule. In `--auth required` mode the server enforces it; in local mode you are an administrator. Through the API, send `force: true` with a `reason` on `POST /requirements/{uid}/transition` or `PUT /requirements/{uid}`; without a reason the call is refused with 422. **Forced moves** in the same panel lists every item that is still in a state it was forced into (`GET /rules/overrides`). `req validate --rules` prints those as *Forced* and does not fail on them.

**Try it first.** The panel's **Dry run** (and `POST /rules/preview`) shows what a move would block, warn about and roll up, without changing anything. `GET /requirements/{uid}/transitions` carries the same for each possible move. Responses to a move list `rules.applied`, `rules.suggested`, `rules.blocked` and `rules.warnings` when a rule had something to say.

The defaults are: `up` and `down` as `warn`, `start`, `complete` and `reopen` as `suggest`, `cancel` as `off`.

### 4.1 Parent/child type rules

`hierarchy.yaml` lists which item types may sit under which (`allowed_children`). The top-level `enforce` key controls how strictly this is applied:

| `enforce` | Behaviour |
|-----------|-----------|
| `off` | Rules are ignored. |
| `warn` (default) | Writes succeed; `req validate` reports a `hierarchy_violation` warning. |
| `error` | Creating or moving an item under a disallowed parent (or changing its type so it no longer fits) returns `409 hierarchy_violation`, and validation reports an error. Bulk updates report the failure per item. |

A parent type with no entry in `hierarchy` is unconstrained.

### 4.2 Relationship rules between layers

`cross_layer_rules` in `hierarchy.yaml` say which relationship types may link which item types. They follow the same `enforce` setting as 4.1:

- A pair of types is *governed* when a rule covers it in either direction. Only the relationship types listed for the exact direction are allowed, so a `physical` requirement cannot `satisfies` a `story` (the story satisfies the requirement).
- Pairs no rule mentions are unconstrained, and `relates_to` is always allowed.
- `warn` reports `relationship_violation` in validation; `error` also rejects *new* offending relationships with `409 relationship_violation` (relationships already stored never block unrelated edits).
- Themes, initiatives and epics may `traces_to` / `derived_from` stakeholder needs, and themes and initiatives may link to systems requirements like other agile items.

### 4.3 Automation rules

Rules live in `.groma/automation_rules.yaml` and are edited in the **Automation Rules** panel. One rule looks like this:

```yaml
- id: rule-auto-tag-safety
  name: Auto-tag Safety Critical Items
  enabled: true
  event: requirement_created      # requirement_created | requirement_updated | requirement_approved | status_changed
  condition: {req_type: safety}   # every key must equal the event's value
  action: add_tag                 # set_field (target_field + target_value) | add_tag (target_value)
  target_value: ASIL-D
```

`GET /automation/schema` lists the supported events and actions, and `PUT /automation/rules` validates every rule before saving. An invalid rule returns `422` identifying the rule by position; the panel shows the message under that rule. Rules written in the older panel format (`actions: [...]`, dotted event names such as `requirement.created`) are rejected and must be re-created.

On a new repository the panel shows two example rules from memory. Nothing is written, and the examples do not run, until you save rules.

Rules run synchronously when the matching event is published (see the event list in the README). Conditions are compared with the event payload and the requirement's current fields, so `{status: approved}` on `requirement_approved` matches. Actions are idempotent (a field already holding the value, or a tag already present, is left alone), each execution is logged and recorded in the requirement's history, and changes made by rules do not publish events, so rules cannot trigger each other. Only the events listed above can trigger rules.

---

### 4.4 Writing check

The writing check reads the description, rationale and extended description of each item (plus acceptance criteria) and reports:

| Rule | What it finds | Default |
|---|---|---|
| DOC001 | A term spelled differently from the glossary (for example `api` instead of `API`) | warning |
| DOC002 | A wordy phrase with a shorter form (`in order to`) | warning |
| DOC003 | An acronym used before it is defined (`Real Time Operating System (RTOS)`) | info |
| REQ001 | A vague term that cannot be verified (`fast`, `user-friendly`, `etc`) | warning |
| REQ002 | A requirement description without "shall" | off |

Code blocks, inline code, URLs and HTML are not checked. Findings show under the item in the editor, for the whole repository in **Requirements > Writing check** (the **Check** menu), and from `groma lint`. They are not part of `groma validate` unless `include_in_validation` is true.

**Settings** are in `.groma/lint.yaml` (every setting is written out when the repository is created) and administrators can edit them in **Settings > Writing check**: switch rules on and off, set each rule's severity, choose the fields, and edit the glossary, wordy phrases, vague terms and acronyms that need no definition.

**Vale.** [Vale](https://vale.sh) is an optional prose linter. Run `groma tools` to download it (the setup scripts `dev.sh`, `dev.ps1` and `run.ps1` do this for you whenever they check the virtual environment), then turn on "Use Vale". Groma generates a Vale configuration from the settings (styles, checks to turn off, lowest alert level, time limit), or uses your own `.vale.ini` if you give its path. Styles go in `.groma/vale/styles` unless you set another folder. If Vale is missing or fails, the built-in rules still run and the settings page says Vale was not found.

## 5. Modules, Variant Overlays & Parameter Substitution

### 5.1 Reusable Modules
Store shared requirements in `requirements/modules/<module-id>/`, with the manifest in `_module.yaml`. Repositories from before this layout keep their modules in `modules/<module-id>/` until `req migrate` moves them. Import external git repository modules using:
```bash
groma import <module-id>
```

### 5.2 Parameter Substitution & Overlays
Product manifests (`products/<product-id>/_product.yaml`) can parameterize shared module requirements using template variables:

```yaml
id: iot-sensor-v2
title: "IoT Sensor Variant 2"
variables:
  max_voltage: "12V"
  sampling_rate: "100Hz"
modules:
  - id: power-management-module
    overrides:
      REQ-010:
        priority: critical
```

Requirements containing `{{max_voltage}}` will automatically substitute `"12V"` during tree building and API export.

## 6. Security and Access Control

### 6.1 Authentication modes
| Mode | How to select | Who can connect | Login |
|---|---|---|---|
| `local` (default) | `groma serve` | This machine only (loopback). Other addresses receive 403. | Not required |
| `required` | `groma serve --auth required` or `GROMA_AUTH=required` | Anyone who can reach the port | Required for every call |

- `groma serve` refuses to start on a non-loopback `--host` unless `--auth required` is given.
- The `groma-server` executable always starts in `required` mode.
- If you put a reverse proxy on the same host in front of Groma, every client appears to come from the loopback address. Use `required` mode in that case.
- Public in `required` mode: `/health`, `/version`, `/auth/login`, the web UI's static files and `/badge/*`.

### 6.2 Accounts and roles
There is no default account. Older repositories that still contain the `admin` / `admin123` account created by version 0.5.0 and earlier have that login refused. Reset it with `groma user passwd admin`.

| Role | Can do |
|---|---|
| `viewer` | Read everything. Cannot change anything (the editor is read-only and the buttons are hidden). |
| `editor` | Add and change requirements, principles, decisions, comments, attachments, approvals and status. Cannot delete, and has none of the administrator functions. |
| `admin` | Everything an editor can, plus deleting items, workflows, writing-check settings, configuration, vocabularies, custom fields, templates, automation rules, repository creation and switching, modules, products, baselines, webhooks and users. |

The rules are in one table (`src/groma/permissions.py`) and are enforced by the server in `required` mode, so the buttons the UI hides are also refused if called directly. `GET /permissions` tells a client what the signed-in role may do. In `local` mode there is one user, who is an administrator.

Only a logged-in administrator can create users through the API. While no accounts exist, the first account can be created from the local machine (`POST /auth/users` or `groma user add`) and is always an administrator.

Send the token returned by `POST /auth/login` as `Authorization: Bearer <token>` (or `X-API-Key`). Browser downloads such as the audit package use an `access_token` query parameter, which is accepted on GET requests only. WebSocket clients connect to `/ws?token=<token>`. Tokens are standard signed JWTs (algorithm, issuer, audience and expiry are checked) that last 12 hours, after which the user logs in again. Deleting a user, changing their password or changing their role invalidates their existing tokens immediately. In the web UI, a 401 response opens the login dialog.

**Browser sessions.** `POST /auth/login` also sets two cookies, both `HttpOnly` and `SameSite=Strict` (and `Secure` over HTTPS or when a proxy sends `X-Forwarded-Proto: https`): `groma_session`, a 30-minute access token, and `groma_refresh`, a 7-day refresh token that is only sent to `/auth`. The web UI uses these cookies, so no token is kept in `localStorage` and page scripts cannot read it. When the access cookie expires the UI calls `POST /auth/refresh`, which issues a new pair, and retries the request. A session cannot be extended past 30 days from the original login. `POST /auth/logout` clears both cookies. Because the browser attaches cookies automatically, any request that authenticates by cookie and changes data (anything except `GET` and `HEAD`, including `/auth/refresh` and `/auth/logout`) must carry an `X-Groma-CSRF` header; the value is ignored, but a cross-site form cannot set it. WebSocket connections authenticated by cookie are refused when the `Origin` host differs from the server's. Scripts are unaffected: bearer tokens and `X-API-Key` need no CSRF header. If the UI is pointed at a different server (the **Server URL** field in the login dialog), cookies cannot be used across origins, so that mode keeps the bearer token in the browser.

Passwords are stored as PBKDF2-HMAC-SHA256 with 600,000 iterations (the count is stored with each hash). Older, weaker hashes keep working and are upgraded automatically at the user's next login. Passwords are used exactly as typed, including leading and trailing spaces. After five failed logins within a minute for the same account or from the same address, `POST /auth/login` answers `429` with a `Retry-After` header. The counters are kept in memory, so they reset when the server restarts and are per process.

### 6.2d CSV import

`POST /import/csv/upload` (and **Import CSV** in the UI) is all or nothing. Every row is checked first: a title is required, IDs must be valid, unique within the file and not already used, parents must exist in the file or the repository, and each row needs the same number of columns as the header. If anything is wrong the response is `422` with a list of `{row, id, error}` and nothing is written. Add `?dry_run=true` to validate without importing.

Imported items start in their workflow's initial state, whatever the `status` column says, so nothing arrives pre-approved. An administrator can pass `?keep_status=true` to keep a valid `status` value. If the import fails while it is being applied, the items already created are removed again. Imports are not committed automatically; commit them as you would any other change.

### 6.2c Merges in progress

While a Git merge, rebase, cherry-pick or revert is in progress, or any file is unmerged, every write request (`POST`, `PUT`, `PATCH`, `DELETE`) returns `409 conflict`. Reads still work, and the `/git/`, `/repo/` and `/auth/` routes stay available so the conflict can be resolved. The check looks for Git's in-progress markers and unmerged index entries, so it costs a few milliseconds regardless of repository size.

### 6.2b Baselines

`POST /baselines` tags the last commit. If requirements, principles, decisions, modules or products have uncommitted changes, it answers `409 dirty_working_tree` and lists the affected IDs, because the tag would not contain them. Commit first, or pass `allow_dirty: true` to proceed anyway. The tag message then records which items were left out. The Baselines panel asks for confirmation in the same situation.

### 6.2a Item IDs

A requirement's human ID (for example `FR-042`) is generated automatically, or you can supply one. Supplied IDs may contain letters, digits, `_`, `.` and `-` (up to 64 characters, not starting with `.` or `-`). Creating or renaming an item to an ID that another live item already uses returns `409 duplicate_id`; deleted items release their ID. `GET /requirements/{id}` accepts either the UID or the human ID, and `req validate` reports an error `duplicate_id` if duplicates arrive another way (for example a Git merge). Cloning picks `-COPY`, `-COPY2`, ... so clones never collide.

### 6.2e GitHub commit, issue and pull request links

With `GROMA_GITHUB_WEBHOOK_SECRET` set, a signed webhook to `POST /webhooks/github` links GitHub activity to the requirements and work items it mentions, by human ID (`Fixes FR-001`, case-insensitive) or UID. Only references that match an existing, non-deleted item are used, so `UTF-8` or `CVE-2024-1234` link nothing. In the GitHub repository's webhook settings, choose the **Pushes**, **Issues** and **Pull requests** events.

- **Commits** (`push`): each commit is linked to the items its message mentions. Stored in `.groma/commit_links.yaml`, read with `GET /requirements/{uid}/commits`. The same commit is never linked twice. In shared-repo mode there is no server to receive the webhook, so the commits are read from the repository's own `git log`.
- **Issues and pull requests** (`issues`, `pull_request`): linked to the items their title or description mentions. Every event brings the issue as it is now, so the link follows it: the title and state (open, draft, merged or closed) are updated, the link goes when the mention is taken out or the issue is deleted, and comes back if the mention returns. Stored in `.groma/github_links.yaml`, read with `GET /requirements/{uid}/github-links`.

None of these change the item: not its version, history, hash or suspect flags. The item's **Trace, Progress & Quality** tab lists them under **Development**, open pull requests and issues first, each opening on GitHub.

### 6.2f Short links

`/go/<ID>` (for example `http://groma.local:8765/go/CL-FR-1`) opens the requirement, work item, principle or decision with that human ID or UID, in any case. Paste it into issues, chat or documents; the **link** button beside an item's ID in the editor copies it. In the browser `#/go/CL-FR-1` works the same way.

`/go/` needs no login and looks nothing up: it sends the browser to the app, which finds the item with `GET /lookup/<ID>` (signed in, in `required` mode). So the link still opens the item after the sign-in page, and the link itself never says whether an ID exists. An unknown ID shows a message and opens nothing.

### 6.3 Approvals and signatures
- The approver is the logged-in user. Sending a different `approved_by` returns 403, and viewers cannot approve. In `local` mode the name in the request is recorded with `identity_verified: false`. In `shared-repo` mode it is the name in your git settings, and you need a signing key (see [section 8.5](#85-who-approved-what)).
- Approval signatures cover the approved content, not only the version and user. A server, and anyone who ran `groma key init`, signs with an Ed25519 key (`SIG-v3`), which verifies in every clone. Without a key, `local` mode signs with this checkout's secret (`SIG-v2`), which only verifies here. `groma validate` reports:
  - an error `approval_signature_invalid` if the record or signature has been altered;
  - a warning `approval_stale` if the content changed after approval, which means it needs re-approval;
  - a warning `approval_signature_legacy` for older `SIG-v1` signatures, which cannot detect content changes. Re-approve to upgrade them.
  - a warning `approval_signature_unverifiable` for a `SIG-v2` signature made with a secret that is not in this clone;
  - an error `approval_evidence_missing` when `validation.approval_evidence` asks for more than the approval has.
- Approving, bulk-updating or cloning is refused while the working tree has unresolved merge conflicts, and a status change must be a legal workflow transition (409 `workflow_guard`).

### 6.4 Secrets
- `.groma/.secret_key` (signs tokens and `SIG-v2` approvals), `.groma/.signing_key` (the key a server signs approvals with) and `.groma/users.yaml` (password hashes) are created with owner-only permissions and are added to `.gitignore` automatically. If either was ever committed, rotate the key and remove the files from history. Existing signatures stop verifying after rotation.
- `GET /ws` follows the same authentication as the API (`?token=` in `required` mode). A refused connection closes with code `4401` (login required) or `4403` (non-local client in local mode). Client messages are limited to 64 KB (close code `1009`), and only `PRESENCE`, `CURSOR`, `LOCK_FIELD`, `UNLOCK_FIELD` and `CO_EDIT` messages with an object payload are relayed.
- Webhook targets are resolved before every delivery and refused if any address is loopback, private, reserved or multicast. Link-local addresses (cloud metadata, `169.254.0.0/16`) are always refused. For an internal receiver set `allow_private: true` on that webhook in `config.yaml`. Redirects are never followed. The check runs just before sending, so a DNS answer that changes between the check and the connection is not fully excluded.
- Webhook secrets are write-only. The API returns `"secret": "********"` and `"has_secret": true`. Sending the placeholder back unchanged keeps the stored secret.

### 6.5 Environment variables
| Variable | Purpose |
|---|---|
| `GROMA_AUTH` | `local` or `required`. Same as `--auth`. Default: `required` in `server` mode, else `local`. |
| `GROMA_MODE` | `local`, `server` or `shared-repo`: overrides the repository's `mode` on this machine. Same as `req serve --mode`. |
| `GROMA_KEY_DIR` | Folder with your private signing keys, instead of `~/.groma/keys`. |
| `GROMA_VALE_VERSION` | The Vale version `groma tools` installs (default: the latest release). |
| `GROMA_TOOLS_DIR` | Where `groma tools` keeps the tools it installs (default `~/.groma/tools`). |
| `GROMA_GITHUB_WEBHOOK_SECRET` | Shared secret for `POST /webhooks/github`. Requests must carry a matching `X-Hub-Signature-256` (HMAC-SHA256 of the body), otherwise `401`. Without a secret the endpoint is disabled (`503`). The endpoint is authenticated by its signature, not by a login. |
| `GROMA_MAX_UPLOAD_MB` | Largest attachment upload in megabytes (default `25`). Larger bodies get `413` and nothing is stored. Each item holds at most 100 attachments (`409` beyond that). |
| `GROMA_CORS_ORIGINS` | Comma-separated extra browser origins allowed to call the API. Localhost origins are always allowed. |
| `GROMA_ALLOWED_HOSTS` | Comma-separated extra `Host` names accepted in `local` mode (for example a reverse proxy name). Only loopback names are accepted by default, which blocks DNS rebinding. |
| `GROMA_REPO_ROOTS` | Path-separator-separated directories that `/repo/init` and `/repo/switch` may use. Unset means any directory. |
| `GROMA_DISABLE_REPO_SWITCH` | Set to `1` to disable `/repo/init` and `/repo/switch`. |
| `GROMA_WATCHER` | Set to `0` to stop the server watching the repository for edits made outside it (the file watcher is on by default). |
| `GROMA_REPO` | Default repository root. |

`/repo/init` and `/repo/switch` are accepted only from the local machine, whatever the mode.

### 6.6 Other input restrictions
- Product and module IDs may contain letters, digits, `_`, `.` and `-` (maximum 64 characters, not starting with `.` or `-`).
- Git refs and baseline names that begin with `-`, contain `..` or whitespace are rejected with 422.
- Remote module `git_remote` values must be `https`, `http`, `ssh` or `git` URLs (or `user@host:path`). Local paths and `file://` are rejected, and git failures are reported instead of ignored.
- Rendered Markdown and diagram SVG are sanitised, so script, event handlers and `javascript:` links are removed.

## 7. Behaviour Notes

- **Commits:** committing a requirement or decision commits only that file. Other staged changes stay staged. The commit SHA is no longer written into the YAML; the history view reads it from git. Committing with nothing staged returns 409.
- **History:** a requirement's change history is append-only. It is no longer cut to 20 entries.
- **CLI and server:** the `req` commands work on the repository files directly and need no server. A running server picks up those edits through its file watcher, so the CLI and the web UI can be used side by side.
- **Saving:** YAML files are written atomically (temporary file, then rename).
- **Configuration:** `PUT /config`, `PUT /workflow` and `PUT /enums/repo` validate before saving and return 422 with the field errors, so a bad request can no longer stop the repository loading.
- **Baselines:** `GET /baselines/{name}/diff` returns the changes since the baseline, and `GET /baselines/compare` compares the two baselines you name. Unknown baselines return 404.
- **Bulk update:** the response gains an `errors` map (uid to reason). Items whose status change is not a legal transition are listed in `failed`.
- **Real-time events:** WebSocket clients now receive server events such as `status_changed`.

## 8. Working with a shared remote

In `shared-repo` mode there is no Groma server. Everyone has a clone of the requirements repository, works in it with their own Groma, and shares through a git remote such as GitHub. Pull requests, required checks and code owners do what a server's roles would do.

### 8.1 Set up the repository (one person, once)

```bash
groma init agile --repo my-reqs --id my-reqs --title "My requirements" --mode shared-repo
cd my-reqs
git remote add origin <url> && git push -u origin main
groma ci init --codeowners @your-org/req-admins     # checks for pull requests, and who reviews the settings
git add .github && git commit -m "Checks" && git push
```

For a repository you already have, run `groma mode shared-repo` and `groma setup` in it, then commit `.groma/config.yaml` and `.gitattributes`.

Then, in the settings of the git host, protect `main`: require the **groma / check** job, require a review, and require a review from code owners. The code owners line covers `.groma/`, which holds the workflow, the settings and everybody's public signing keys.

### 8.2 Join (each person, once per computer)

```bash
git clone <url> my-reqs && cd my-reqs
git config user.name "Your Name"      # if git does not know you yet; approvals and history carry this name
git config user.email you@example.com
groma setup                           # groma's merge rules for git, and anything else to fix
groma key init                        # your key for signing approvals, and its public half in the repository
groma serve --browser
```

`groma key init` commits your public key to `.groma/keys/`. Get it to `main`, by `groma sync` or a pull request, before the first approval you sign. The private key stays in `~/.groma/keys/` on your computer: back it up, and do not share it. On another computer, run `groma key init` again to add a second key. Approvals signed with the first one stay valid.

### 8.3 Day to day

1. **Get the others' work** with **⇅ Sync** in the header, or `groma sync`. It pulls, checks the result and pushes your commits. The arrows on the button count commits to pull and to push.
2. **Edit and commit** as usual. New items get a provisional ID such as `FR-~1A2B3C4D`. It becomes the next free number once it is on `main`, so two people never pick the same one.
3. **For changes that need a review**, start a change set (**Change sets**) before you edit. It is an ordinary branch, `changeset/<name>`: push it and open a pull request.

Comments, review requests and saved filters travel with the repository. Your inbox is worked out from them after each pull, and what you have read stays on your computer.

### 8.4 When two people change the same thing

Different items never conflict. Different fields of one item are merged by Groma, if `groma setup` was run in that clone. The same field changed in two ways is a conflict for you to settle: Sync stops, and Groma refuses changes until it is resolved.

```bash
git status                            # which files
# Edit each file: keep one side of every <<<<<<< ... >>>>>>> block, and delete the markers.
groma resolved requirements/<uid>.yaml
git rebase --continue
groma sync
```

`git rebase --abort` goes back to before the sync. The git host does not use Groma's merge rules, so a pull request can show a conflict that `git merge origin/main` on your computer resolves by itself.

### 8.5 Who approved what

An approval in a clone is signed with the approver's key, over the item, its content, the approver and the date. Everyone can check it, and so does the pull request check. It names whoever `git config user.name` says is working in the clone, and is refused until that person has a key.

`validation.approval_evidence` in `.groma/config.yaml` says what an approval has to have:

| Value | `groma validate` fails when |
|---|---|
| not set | a signature is wrong |
| `item_signature` | an approved item has no valid signature by the approver's own key, or a server's |
| `signed_commit` | the commit that brought the approval in is not signed with the approver's key |
| `both` | either is missing |

For signed commits, also set `git.sign_commits: true`. Groma then signs with your own git signing setup or, when git has none, with your Groma key. Only SSH keys that are in `.groma/keys/` count. **Merge pull requests with merge commits**: a squash or rebase merge makes a new commit that the approver has not signed.

`groma verify --approvals` lists both kinds of evidence for every approval, and the audit package contains them with the public keys. Approvals made before you had keys are signed with a secret that only the clone they were made in has. Elsewhere they are reported as a warning, `approval_signature_unverifiable`: approve again to replace them.

### 8.6 What needs a server

- Logins and roles. In a clone everybody can do everything locally, and the protected branch decides what gets in.
- Outgoing webhooks. They would announce changes that have not been pushed.
- GitHub links to issues and pull requests. Commits that mention an item are read from the history instead.
- Seeing who else is working on an item, and field locks (`GET /ws`).

### 8.7 A server and clones together

A server can share the branch with people who work in clones. Its checkout needs a remote it can fetch from and push to without a prompt. In `.groma/config.yaml`:

```yaml
mode: shared-repo                     # for the clones; start the server with GROMA_MODE=server
server:
  upstream:
    remote: origin
    branch: main
    interval: 60                      # seconds between fetches
    push: direct                      # or: branch
```

The server fetches every `interval` seconds and brings in new commits without a restart. After each commit made on the server it pushes, with the person who made the change as the author. It signs approvals for the person who is logged in with a key of its own, and commits the public half as `.groma/keys/_server.pub`.

- **`push: direct`** pushes to the branch. If the server and the remote both have new commits, **the server stops accepting changes** and says so at the top of every page, until an administrator presses **⇅ Sync**. Nothing is combined without a person deciding to.
- **`push: branch`** is for a protected branch. The server pushes to `server/main`, and opens a pull request when GitHub's `gh` command is installed and signed in there. Other people's changes are merged in as they arrive. Only a conflict stops changes, and an administrator then resolves it in the server's checkout.

An item that is edited on the server but not committed yet is never overwritten. If the remote changes the same item, the server waits and shows a message until the edit is committed or discarded.
