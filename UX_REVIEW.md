# `reqtool` — Full UX, UI Design, Layout & User Flow Review

This document combines:
* **Part 1:** Comprehensive UX & Product Architecture Review (Strengths, Information Architecture, Concrete Bugs & Disconnected Controls, CLI UX, Web UI Deep-Dive, and Prioritized Roadmap)
* **Part 2:** UI Design Logic, Spatial Layout, Step-by-Step User Flows, and Ease-of-Use Scorecard

---

# Part 1: Comprehensive UX & Product Architecture Review

This review evaluates `reqtool` across its **Command-Line Interface (CLI)**, **React Web UI workstation**, **data/workflow mental model**, **information architecture**, and **onboarding/day-to-day ergonomics**.

## 1.1 Executive Summary & What `reqtool` Does Exceptionally Well

`reqtool` is a remarkably well-conceived tool for embedded, systems, and agile engineering teams. Before diving into friction points, several UX design decisions stand out as best-in-class:

1. **Zero-Friction Distribution & Startup:** Pre-building the React UI (`src/reqtool/ui/dist/`) into the Python package and offering instant scaffold variants (`req init demo`, `req init defaults`, `req init agile`, `req init systems`) makes time-to-first-value under 30 seconds.
2. **Progressive Guard Enforcement (`TransitionDialog`):** Rather than failing status transitions with opaque errors, `TransitionDialog.jsx` intercepts guarded transitions (both in the Editor and when dragging cards on the Kanban board) and prompts only for the missing fields/acceptance criteria, with optional rule-override justification (`ForceDialog`) and automated parent roll-up suggestions (`SuggestDialog`).
3. **Dual-Layer Transparency (`StatusStrip`):** The 3-part change strip in `ItemInsight.jsx` (`Editor: modified/saved` · `Git: clean/modified/staged` · `Version: vN`) solves one of the hardest UX problems in git-backed web apps: explaining the difference between *saving to disk* (`Ctrl+S`) and *committing a version to git* (`Save & Commit`).
4. **Live Writing & Structural Feedback:** The non-blocking `WritingStrip` (INCOSE/Vale prose checks), live duplicate/quality suggestions in `ItemInsight`, and visual Mermaid workflow preview in `WorkflowEditor.jsx` turn governance into helpful coaching rather than bureaucracy.
5. **Searchable, Keyboard-Navigable Overflow Menu:** The `⋯ More` menu in `Header.jsx` supports instant filtering and full arrow/Home/End/Enter keyboard navigation.

---

## 1.2 Information Architecture & Logical Structure

### Overlapping & Duplicate Panels Across Sidebar and `"⋯ More"` Menu
As `reqtool` has grown to ~25 overlay panels, several concepts now live in **two or three different places** with slightly different capabilities, forcing users to guess which view is "canonical":

```mermaid
flowchart TD
    subgraph Sidebar["Left Sidebar Tabs"]
        S_Reqs["Reqs (Product Tree)"]
        S_Princ["Principles (Tree)"]
        S_Dec["Decisions & TBDs (List)"]
        S_Mod["Modules (Read-only List)"]
    end

    subgraph HeaderBar["Header Top Bar"]
        H_Val["✓ Validate"]
        H_Exp["↓ Export"]
        H_Met["⊕ Metrics"]
    end

    subgraph MoreMenu["⋯ More Menu (23 items)"]
        M_Over["◔ Overview & release gate (6 tabs: Overview, Gate, Trend, Coverage, Health, Tests)"]
        M_Views["◫ Views (8 tabs: Hierarchy, Structure, Coverage, Impact, Flow, Burn-up, Decisions, Principles)"]
        M_Cov["⊞ Coverage (CoveragePanel)"]
        M_Dec["⚖ Decisions & ADRs (DecisionsPanel with ATAM form)"]
        M_Mod["▦ Modules (ModulesPanel with bump/verify/pin/clone)"]
    end

    S_Dec -. "Duplicates but lacks ATAM options editor" .-> M_Dec
    S_Mod -. "Duplicates but lacks create/bump/pin/verify" .-> M_Mod
    H_Met -. "Overlaps 80% with" .-> M_Over
    H_Met -. "Identical data to" .-> M_Cov
```

* **Three different "Metrics / Overview / Coverage" panels:**
  * Header `⊕ Metrics` opens `MetricsPanel.jsx` (`GET /metrics`).
  * `⋯ More → ⊞ Coverage` opens `CoveragePanel` (`Tools.jsx`), which *also* calls `GET /metrics` and renders the exact same status bar, quality gaps, and priority bars!
  * `⋯ More → ◔ Overview & release gate` opens `OverviewPanel` (`Insight.jsx`), which includes an `Overview` tab and a `Coverage` tab (source-to-target type matrix), while `⋯ More → ◫ Views` *also* has a `Coverage` tab (treemap by status/verification).
* **Two different Decisions experiences:**
  * Clicking a decision in the **Sidebar `Decisions` tab** opens `DecisionEditor` in the main pane (`Editor.jsx`), which shows `Context`, `Rationale`, and `Chosen option`, plus `Affected Requirements` — **but omits the ATAM analysis & Options pros/cons fields**!
  * Opening `⋯ More → ⚖ Decisions & ADRs` opens `DecisionsPanel` (`Insight.jsx`) in a side drawer, which *does* have the `Options (pros/cons)` and `ATAM analysis` fields, **but omits `Affected Requirements`, `Owner`, `Priority`, `Due Date`, and `Save & Commit`**!
* **Two different Modules experiences:**
  * The **Sidebar `Modules` tab** (`Sidebar.jsx`) is a read-only viewer that cannot create modules, bump versions, verify locks, or pin remote refs.
  * `⋯ More → Admin → ▦ Modules` (`Insight.jsx`) has all module management actions (`+ New module`, `Verify`, `Import into product`, `Bump patch/minor/major`, `Clone`, `Remote pin/fetch`), but doesn't list or open the individual requirements inside the module!
* **Two Workflow panels:**
  * `WorkflowEditor.jsx` edits `.reqtool/hierarchy.yaml` workflows and has a button at the bottom ("Edit the fallback workflow") that closes `WorkflowEditor` and opens legacy `WorkflowPanel.jsx` (which even contains a stale hint telling users to edit `.reqtool/defaults/workflow.yaml`).

> **Consolidation Recommendation:**
> 1. **Merge `DecisionForm` (ATAM + Options pros/cons) into the main `DecisionEditor` in `Editor.jsx`** and retire the separate `DecisionsPanel` drawer (or have the menu item simply switch the sidebar to the `Decisions` tab).
> 2. **Unify `Modules`:** Bring the module management actions (`+ New`, `Verify`, `Bump`, `Pin`) into the main editor pane when a module is selected in the Sidebar `Modules` tab (or when clicking a `__module__` group node in the product tree!).
> 3. **Merge `MetricsPanel`, `CoveragePanel`, and `OverviewPanel`** into one unified **Project Overview & Health** dashboard accessible directly from the top bar.

### The "Product vs. Unassigned Requirement" Trap
* **Where it happens:** In a newly initialized repository (`req init`, `req init defaults`, `req init agile`, or `req init systems` — i.e., every init mode except `demo`), **no Product exists by default**.
* When the user opens the UI:
  * The left sidebar says **"No product selected — Use the product dropdown in the top bar to select a product, or create a new one with + Product"** (`Sidebar.jsx`).
  * Meanwhile, the main Editor empty state (`Editor.jsx`) prominently displays **"Quick create"** and **"From template"** buttons!
  * If the user clicks any Quick Create button while `activeProduct` is null, or creates requirements via the CLI (`req new requirement`, `req new-agile story`), the requirement is created on disk in `requirements/<uid>.yaml`, **but it is not added to any product's `root_requirements`** (`createItem.js`).
  * Even worse: if the user *later* creates a Product via `+ Product`, previously created requirements **still do not appear in the sidebar tree** because `_product.yaml` starts with an empty `root_requirements` list and the sidebar calls `GET /products/{id}/tree`!

---

## 1.3 Concrete Bugs & Disconnected UI Controls Discovered

During code inspection, several functional UX bugs and dead controls were identified:

1. **Broken "Save Details" in Repository Management Modal (`RepoModal.jsx:47`)**
   In `RepoModal.jsx` line 47, submitting the "Repo Details & Description" form calls:
   ```js
   await api.config.update({ repo_title: editTitle.trim(), repo_description: editDesc.trim() });
   ```
   However, in `api.js` line 145, `api.config` only defines `{ get: () => get('/config') }` (`PUT /config` is marked `backend-only` in `ui-coverage.yaml`). Clicking **Save Details** throws `TypeError: api.config.update is not a function`. Additionally, `RepoModal` defaults to `tab = 'switch'` (line 11) even though `Repo Details & Description` is the first tab button on the left (line 138).

2. **Layout Split Bug in Task Management Sidebar (`Sidebar.jsx:818-829`)**
   When switching the sidebar to **Task Mgmt**, `Sidebar.jsx` renders `<div className="sidebar-content"><TaskSidebarPanel /></div>` (lines 818–821) and then *unconditionally* renders a second empty `<div className="sidebar-content">` (lines 824–829). Because `.sidebar-content` has `flex: 1; overflow-y: auto;`, the empty div consumes 50% of the sidebar's vertical height at the bottom.

3. **Mermaid Preview Does Not Render Diagrams in Diagram Canvas (`DiagramPanel.jsx:148-156`)**
   In `DiagramPanel.jsx`, when `Mermaid.js (Client-side)` is selected, the right-hand preview pane ("Mermaid Specification View") renders `<pre>{code}</pre>` (raw source text) instead of passing `code` to the existing `<MermaidView source={code} />` component used in `Views.jsx` and `WorkflowEditor.jsx`.

4. **Dead Filter Checkboxes in Traceability Matrix Header (`TraceabilityPanel.jsx:12-40`)**
   `TraceabilityPanel.jsx` renders three checkboxes in the panel header (`requires`, `derived_from`, `satisfies`) bound to `relFilter`, but `relFilter` is never passed to `<TraceGrid />` or used to filter `matrix.requirements`. Toggling them has no effect.

5. **Unused `FieldHelp` Component & Unwired AI Analysis Endpoints**
   * `Help.jsx` (lines 315–338) defines `export function FieldHelp({ field })` with helpful tooltips for 11 core fields (`ID`, `Status`, `Priority`, `Type`, `Domain`, `Owner`, `Assignee`, `Iteration`, `Estimate`, `Rationale`, `Relationships`), but it is never imported or rendered in `Editor.jsx`.
   * `api.js` (lines 298–299) defines `api.analysis.generateAc` (`POST /analysis/generate-ac`) and `api.analysis.generateTests` (`POST /analysis/generate-tests/{uid}`), and `ui-coverage.yaml` marks both as `surfaced` (because `scripts/check_ui_coverage.py` scans `api.js` alongside components), but no UI component calls either method. Surfacing a `"✨ Suggest ACs"` button in `ACEditor` and a `"🧪 Generate test cases"` button in the `Verification` section would unlock already-built backend features.

---

## 1.4 CLI UX Review (`req` / `reqtool`)

### Offline vs. Server-Required Inconsistency
Most CLI commands work directly against the filesystem (or auto-fallback to `Store(root)` when the server isn't running), which is great for git hooks and CI. However:
* **`req diff` and `req stats` (`queries.py:237-305`) crash when the server is not running:**
  * Both commands accept `--repo`, compute `root = Path(repo).resolve() if repo else _repo_root()`, and then **never use `root`** — they call `_get("/diff?...")` and `_get("/metrics")` unconditionally!
  * If `req serve` is not running on port 8765, running `req stats` or `req diff` dumps a raw Python `httpx.ConnectError` stack trace instead of computing diff/metrics in-process from `Store(root)` (like `req validate`, `req gate`, `req doctor`, and `req query` do).
  * If `req serve` *is* running against Repo A, running `req stats --repo /path/to/repo-b` silently returns stats for Repo A!

### Documentation vs. CLI Drift
* **Missing `req baseline` command:**
  * `README.md` (lines 330–331) documents `req baseline create <name>` and `req baseline list` in the CLI Reference.
  * No `baseline` subcommand exists in `src/reqtool/commands/`.
* **Query syntax mismatch in README:**
  * `README.md` (line 339) documents `req query 'status = approved'`, whereas the actual query parser (`features.py` line 62 and `Insight.jsx` line 518) uses colon syntax: `req query 'status:approved no:verification'`.

### Interactive Creation & Scripting Ergonomics
* **`req new` and `req new-agile` are strictly interactive:**
  * Neither `req new requirement` nor `req new-agile story` accepts CLI flags (e.g., `--title`, `--description`, `--owner`, `--parent`). Every invocation blocks on `click.prompt(...)`, making it impossible to script requirement creation from the CLI or AI coding agents without starting the HTTP server.
* **`req new` vs. `req new-agile` split:**
  * Having two top-level creation commands (`req new requirement|principle|tbd` and `req new-agile story|task|bug|...`) is slightly awkward, and `req new decision` is missing (only `req new tbd` exists, even though `tbds/` was migrated to `decisions/`).
  * **Recommendation:** Unify under `req new <type>` (e.g. `req new story`, `req new functional`, `req new decision`, `req new principle`, `req new tbd`) with optional `--title`, `--desc`, `--owner`, `--parent` flags that bypass prompts when provided.
* **`req show` output readability:**
  * `req show US-001` dumps raw `json.dumps(item, indent=2)` (including `content_hash` and nested arrays). Adding a human-readable default card view in the terminal (with `--json` / `--yaml` flags for machine output) would make `req show` much more pleasant for CLI users.

---

## 1.5 Web UI & Interaction Design Details

### Editor Ergonomics (`Editor.jsx`)
* **5 Tabs Hide High-Frequency Metadata:**
  * When editing a requirement, the 5 tabs are:
    1. `Content` (ID, Parent, Title, Shall statement, Rationale, Extended description, ACs, DoR/DoD)
    2. `Classification & Ownership` (Status, Priority, Type, Domain, Risk, Component, Owner, Assignee, Teams, Tags, Iteration, Estimate, Feature, Discipline, Safety)
    3. `Relationships & Links` (Relationships, External Links, Constraints, Assumptions, NFRs, Strategic/Custom fields, Attributes)
    4. `Approval, Review & History` (Verification, Approval, Review, Implementation, History, Attachments, Discussion)
    5. `Trace, Progress & Quality` (Lifecycle, Traceability, Progress/Impact, Advisory Writing Quality, Similar Requirements, Reviews & Approvals)
  * **Friction points:**
    * **Priority, Owner, Assignee, Iteration, and Estimate** are buried on Tab 2 (`Classification & Ownership`), yet they are the most frequently changed fields during backlog grooming and requirements triage. Putting a compact metadata bar or right-hand inspector column on Tab 1 (or in the header sub-bar) would eliminate constant tab-switching.
    * **Reviews & Approvals appear in two places** with different semantics: Tab 4 (`Approval, Review & History`) has raw dropdowns/inputs for `approval.status` and `approval.approved_by`, whereas Tab 5 (`Trace, Progress & Quality`) has the actual workflow action buttons (`Request review` and `Approve this version` with cryptographic content-hash binding!). Users on Tab 4 may manually flip the dropdown instead of using the hash-bound approval button on Tab 5.
    * **Tab Badges / Counts are missing:** Users cannot tell without clicking Tab 3 or Tab 4 whether an item has 0 or 5 relationships, attachments, or discussion comments. Adding count pills (e.g., `Relationships & Links (4)`, `Discussion (2)`) would provide instant scent of information.

### Markdown Editing & CodeMirror Sizing
* In `Editor.jsx` (lines 123–131), `CodeMirrorEditor` is given a fixed pixel height (`height={`${rows * 22}px`}`) and no resize handle (`resize: vertical` only applies to `<textarea>`, not `.cm-editor`). For long requirements or rationales, a fixed 88px (`rows=4`) or 154px (`rows=7`) box feels cramped. Adding `minHeight` + CSS `resize: vertical; overflow: auto` on `.md-codemirror` (or auto-growing CodeMirror up to a max height) would significantly improve writing comfort.

### Visual & Theme Consistency (Dark vs. Light Mode)
* While `index.css` (lines 7–86) defines a clean design token system (`--bg-base`, `--bg-surface`, `--bg-elevated`, `--border`, `--accent-blue`, `--accent-green`, `--accent-red`), several newer components (`RepoModal.jsx`, `LoginModal.jsx`, `DiagramPanel.jsx`, `IterationsPanel.jsx`, `DuplicateDetectorPanel.jsx`, `Sidebar.css`) reference **undefined CSS variables**:
  * `var(--bg-primary)`, `var(--bg-secondary)`, `var(--bg-tertiary, #21262d)`
  * `var(--border-color)`
  * `var(--accent-color, #4ea8de)`, `var(--success-color, #4ea8de)`
  * `var(--danger-bg, #3d1c1c)`, `var(--danger-text, #ff8080)`
* Because those variables are not defined in `:root` or `[data-theme="light"]`, those components either render with transparent backgrounds/missing borders or fall back to hardcoded dark-mode hex colors (`#21262d`, `#3d1c1c`) that look broken in Light Mode.

### Browser-Native `prompt()` and `confirm()` Dialogs
* While `TransitionDialog`, `ForceDialog`, `ResolveDialog`, and `CommitModal` use custom themed modals, several newer flows fall back to blocking browser-native `window.prompt()` and `window.confirm()`:
  * Creating a module (`prompt('Module id')` in `Insight.jsx:390`)
  * Cloning a module (`prompt('Id for the copy')` in `Insight.jsx:364`)
  * Starting or merging a change set (`prompt('Name for the change set')`, `prompt('Reviewed by')` in `Insight.jsx:420-421`)
  * Saving a query view (`prompt('Name for this view')` in `Insight.jsx:511`)
  * Creating/copying a workflow (`prompt(...)` in `WorkflowEditor.jsx:231`)
* Replacing these with a small reusable inline popover or input modal (like `+ Product` in `Header.jsx`) will make the UI feel much more cohesive and prevent issues in headless/embedded webviews (`--app` mode).

### Affected Requirements Linking in `DecisionEditor`
* In `Editor.jsx` (lines 1844–1871), the `Affected Requirements` section on a Decision/TBD:
  * Displays already-linked requirements only by their truncated UUID (`{reqUid.slice(0, 12)}...`) instead of resolving their human-readable ID and title (`FR-001 — Thermal Shutdown`) like `ParentPicker` and `RelationshipsEditor` do.
  * Uses a raw `<input>` that only links a requirement if `api.search` returns *exactly 1 match* on `Enter` (otherwise it pops a toast `"3 results -- be more specific"`), rather than showing a clickable search dropdown like `RelationshipsEditor`.

---

# Part 2: UI Design Logic, Spatial Layout, User Flows & Ease of Use

This section evaluates **how logical the UI design, spatial layout, user flows, and day-to-day ease of use are** in `reqtool`.

## 2.1 Spatial Layout & Mental Model: "Workstation vs. Drawer Overload"

At its core, `reqtool` uses a classic **IDE-style 2-pane layout** (Top Bar + 340px Left Sidebar + Main Canvas), which is the right foundation for a technical engineering tool. However, as features were added, **everything beyond the tree and the item editor was built as a modal or slide-over drawer**:

* **23 tools live inside `"⋯ More"` as temporary overlay drawers** (`App.jsx:198-248`).
  * **Why this hurts logical structure:** Major primary workspaces — like **Roadmap**, **Traceability Matrix**, **Overview & Release Gate**, **Views (Diagrams/Burn-up/Flow)**, and **Query** — are treated the same way as rare admin settings like **Webhooks** or **Custom Fields**.
  * **The "Drawer Trap":** Because overlays cover the screen (`panel-overlay`) and close when you click an item (`onClose()`), you cannot keep a **Query result list**, **Validation error list**, **Traceability gap list**, or **Duplicate Detector list** open on the left while fixing items one by one on the right. Every time you click a finding to fix it, the drawer closes, and you have to re-open `"⋯ More"` → re-run the tool → find your place again.
  * **How to make the layout logical:**
    * **Primary Modes belong in a Top/Left Mode Switcher (Main Canvas views):** `Authoring (Tree + Editor)`, `Delivery (Kanban)`, `Roadmap`, `Traceability & Views`, and `Release Gate / Overview`.
    * **Triage lists (Validation, Writing Check, Query Results, Inbox)** should dock into the **Left Sidebar** (or a collapsible bottom/right panel) so you can step through 10 validation warnings and fix each requirement in the Editor without losing your list.
    * **Admin & Configuration** (`Workflows`, `Vocabularies`, `Templates`, `Custom Fields`, `Automation`, `Webhooks`, `Repository`) belong in a single unified **⚙ Settings** view with left-hand tabs, instead of 9 separate items in `"⋯ More"`.

---

## 2.2 Navigation Hierarchy & Mode Switching (`Sidebar.jsx` & `Header.jsx`)

* **Asymmetric Top-Level Switcher in the Sidebar:**
  * The top of `Sidebar.jsx` (lines 775–815) has two big tabs: **`Requirements`** and **`Task Mgmt`**.
  * Clicking **`Requirements`** keeps the Editor in the main pane and reveals 4 sub-tabs (`Reqs`, `Principles`, `Decisions`, `Modules`).
  * Clicking **`Task Mgmt`** completely hijacks the **Main Canvas** to show the Kanban board, while turning the **Left Sidebar** into a giant "Quick Create + 3 Sprint Numbers" panel (`TaskSidebarPanel`).
  * **Why this feels jarring:** A tab *inside* the left sidebar shouldn't unexpectedly swap out the main center canvas while leaving the left sidebar mostly empty. And once you're in `Task Mgmt` (Kanban) and click a card, the Editor slides in as a narrow **520px right-hand drawer** (`index.css:309-322`) — where a 5-tab editor with wide tables/forms feels squished.
* **Two Search Bars with Different Scopes:**
  * The dead-center header search bar says `"Filter tree… Ctrl+K"`. Typing in it *only* filters the Requirement tree in the left sidebar (it doesn't even filter the `Principles` or `Decisions` sidebar tabs when those are active!).
  * Pressing `Ctrl+K` opens a completely separate modal (`CmdPalette`) that searches across Requirements, Principles, and TBDs.
  * **Fix:** Put the tree filter input *inside the sidebar toolbar* directly above the tree (where `Principles` already puts its own `"Search principles..."` input!), and make the top-center header bar the actual global `Ctrl+K` search/command bar.

---

## 2.3 Core User Flows: Step-by-Step Friction Analysis

### Flow A: Authoring & Decomposing Requirements (Daily Core Loop)
* **What works great:**
  * Right-clicking a node in the tree → `+ Add child` automatically queries `allowed_children` from `hierarchy.yaml`. If only one child type is valid (e.g., `Theme → Initiative`), it creates it in one click; if multiple are valid, it pops up a clean type picker (`ChildTypeMenu`).
  * Drag-and-drop re-parenting in the tree shows live green (`drop-ok`) or red dashed (`drop-no`) borders based on hierarchy rules.
* **Where the flow breaks down:**
  1. **Discoverability of `+ Add child`:** Tree actions (`+ Add child`, `+ Add sibling`, `Clone`, `Move to...`) are **only** accessible via **right-click context menu**. There is no hover `+` button or `⋯` button on tree rows (unlike `PrinciplesPanel`, which *does* have a `+` button on category rows!). New users don't know right-click exists in a web app.
  2. **Top-bar `+ New` creates a generic requirement with no type picker:** Clicking `+ New` in the sidebar toolbar (`Sidebar.jsx:446`) immediately creates a blank `"New requirement"` of default type without asking what type (`Stakeholder Need`, `Functional`, `Epic`, `Story`) you want. You then have to go to **Tab 2 (`Classification & Ownership`)** to change its `Type`, which does *not* regenerate its ID prefix (it stays `REQ-001` instead of `SN-001` or `US-001` unless manually edited!).
  3. **Tab-pong when creating an item:** When you create a requirement, you start on **Tab 1 (`Content`)** to write the title, description, rationale, and ACs. To set its **Type, Domain, Priority, Owner, or Iteration**, you must switch to **Tab 2 (`Classification & Ownership`)**. To link it to what it satisfies, you must switch to **Tab 3 (`Relationships & Links`)**.
     * *Fix:* Put a compact **Metadata Header Strip** (Type, Domain, Priority, Owner, Iteration/Estimate) right at the top of the Editor (or in a persistent right-hand properties column on wide screens) so 90% of authoring happens on a single screen without switching tabs.

### Flow B: Saving vs. Committing to Git (Mental Model)
* **The two-step persistence model:**
  * Every edit in the UI requires **Save (`Ctrl+S`)** → which writes the YAML file to disk (making it `Git: modified`).
  * Then **Save & Commit** → which stages the YAML file, increments the semantic version (`patch`/`minor`/`major`), adds an in-file history entry, and runs `git commit`.
* **Where users get confused:**
  * If a user clicks **Save** (`Ctrl+S`) on 5 different requirements as they work, those 5 files are modified on disk (`unstaged`), **not** `staged`.
  * In the top header (`Header.jsx:200-209`), the clickable commit button (`↑ N staged`) **only appears if `stagedCount > 0`**, while `N unstaged` is a **non-clickable dead badge**!
  * Since clicking `Save` creates *unstaged* changes on disk, a user who edits 5 requirements using `Ctrl+S` sees `"5 unstaged"` in the top bar, tries to click it to commit their batch of work, and **nothing happens**! They can only commit one requirement at a time via `Save & Commit` inside each item's editor.
  * *Fix:* Make the `"N unstaged / modified"` badge in the header clickable so it opens `GlobalCommitModal` allowing the user to select/stage modified files and commit a batch in one go.

### Flow C: Review, Approval & Suspect Link Resolution
* **What works great:**
  * When an upstream requirement is edited and saved, `reqtool` warns you *before* saving (`"Saving this change will mark links from FR-012 as suspect. Save anyway?"`), and puts a `⚠ 1` badge right on the downstream tree node and a `Review` / `Clear suspect` button on the relationship row. That is fantastic UX.
* **Where users get confused:**
  * **Two disconnected Approval UIs:**
    * On **Tab 4 (`Approval, Review & History`)**, there is an `Approval` section with a manual dropdown (`Status: pending / approved / rejected`) and an `Approved By` text box.
    * On **Tab 5 (`Trace, Progress & Quality`)**, at the very bottom, there is a `Reviews and approvals` section with a `Request review` button and an **`Approve this version`** button that records a cryptographic content-hash approval (`POST /requirements/{uid}/approve`).
    * Having both a manual unguarded form on Tab 4 and an action workflow on Tab 5 for the same concept is confusing. The action buttons (`Request Review`, `Approve this version`) belong in the Editor header or at the top of Tab 4, and the manual dropdown on Tab 4 should be read-only or replaced by the approval history log.

---

## 2.4 Ease of Use Scorecard & Quick-Win UX Upgrades

| Dimension | Score | Summary | Top Ease-of-Use Upgrade |
| :--- | :---: | :--- | :--- |
| **Visual Hierarchy & Scannability** | **8.5 / 10** | Clean dark/light industrial aesthetic (`IBM Plex Sans` + `IBM Plex Mono`), clear status badges, domain color accents, and progress bars in the tree. | Add item counts to Editor tabs (`Relationships (3)`, `Discussion (2)`) and fix missing CSS variables (`--bg-secondary`, `--border-color`) in newer modals. |
| **Onboarding & First 5 Minutes** | **7.5 / 10** | `req init demo` + `req serve` is magical. Blank/default repos hit a snag when no Product is created yet. | Always scaffold a default Product in `req init` (all variants) so the tree and `+ New` work immediately out of the box. |
| **Authoring & Editing Speed** | **7.0 / 10** | CodeMirror + live writing checks + guard dialogs are great, but 5 tabs force too much tab-switching for basic fields (`Priority`, `Owner`, `Type`), and `+ New` doesn't ask for item type. | Show a type selector on `+ New` (so ID prefix is right from the start) and move `Priority`, `Owner`, `Assignee`, `Domain`, `Estimate` into a persistent top/side properties strip. |
| **Navigation & Findability** | **6.5 / 10** | 23 tools in `"⋯ More"` (with overlapping panels for Metrics/Coverage/Overview, Decisions, and Modules) make users hunt for features. | Consolidate duplicate panels, dock triage lists (Validation/Lint/Query) alongside the Editor so they don't close on click, and move tree search into the sidebar. |
| **Git & Versioning Workflow** | **8.0 / 10** | `StatusStrip` (`Editor` · `Git` · `Version`) is crystal clear, and per-item `Save & Commit` with semver increment is very intuitive. | Make the header `"N unstaged"` badge clickable to batch-commit all modified items in the working tree. |

---

## 2.5 Prioritized Recommendations Roadmap

| Priority | Area | Recommendation | Effort | Impact |
| :--- | :--- | :--- | :---: | :---: |
| **P0 (Fix Now)** | **Bug / UI** | Fix `api.config.update` in `RepoModal.jsx` & `api.js` (and set initial tab to `'details'`). | XS | High |
| **P0 (Fix Now)** | **Bug / UI** | Fix duplicate `.sidebar-content` container in `Sidebar.jsx` when in Task Mgmt mode. | XS | High |
| **P0 (Fix Now)** | **Bug / UI** | Render `<MermaidView source={code} />` instead of `<pre>{code}</pre>` in `DiagramPanel.jsx`. | XS | Medium |
| **P0 (Fix Now)** | **Bug / CLI** | Make `req stats` and `req diff` in `queries.py` respect `--repo` and run offline against `Store(root)` when the server is not running. | S | High |
| **P1 (Quick Win)** | **Theme / CSS** | Alias `--bg-secondary`, `--bg-primary`, `--border-color`, `--accent-color`, and `--danger-bg` in `index.css` so Light Mode and newer panels render with proper borders and contrast. | XS | High |
| **P1 (Quick Win)** | **Onboarding** | Create a default product during `req init` / `req init defaults` / `req init agile` / `req init systems` (or show an "Unassigned / All Requirements" tree when no product is selected) so newly created requirements never vanish from the sidebar. | S | High |
| **P1 (Quick Win)** | **Authoring Flow** | Add hover `+` / `⋯` action buttons on tree rows, add a type picker to sidebar `+ New`, make the header `"N unstaged"` badge clickable for batch commits, and surface `<FieldHelp />` + tab count badges in `Editor.jsx`. | S | High |
| **P2 (Structure)** | **Layout & IA** | Promote primary views (Authoring, Kanban, Roadmap, Traceability, Overview) to top-level workspace modes; dock triage lists (Validation, Lint, Query) into the sidebar so clicking a finding doesn't close the list; merge duplicate panels (`DecisionsPanel` into `DecisionEditor`, `CoveragePanel` + `MetricsPanel` into `OverviewPanel`, `ModulesPanel` into Sidebar `Modules`). | M | High |
| **P2 (CLI)** | **CLI Completeness** | Add `req baseline list` / `req baseline create <name>` (matching `README.md`), add non-interactive flags (`--title`, `--desc`, `--type`, `--parent`) to `req new`, and add a human-friendly terminal view to `req show`. | M | Medium |
| **P3 (Polish)** | **AI / Analysis** | Surface the existing backend endpoints `POST /analysis/generate-ac` and `POST /analysis/generate-tests/{uid}` as action buttons inside `ACEditor` and the `Verification` section of `Editor.jsx`. | S | Medium |
