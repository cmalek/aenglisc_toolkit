# Windows Store Packaging Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship Ænglisc Toolkit to Windows students as a Microsoft Store MSIX built in CI from the existing PyInstaller output, after proving the unpackaged build runs on real Windows.

**Architecture:** A GitHub `windows-2025` job builds the PyInstaller folder (already exists), then `scripts/build_msix.py` renders a checked-in manifest template and packs two MSIX variants with `makeappx.exe`: a **store** package (unsigned, Store identity) and a **test** package (OID publisher, installable with `Add-AppxPackage -AllowUnsigned`). The maintainer uploads the store package to Partner Center by hand. Manual VM tasks gate each step, because no Windows build of this app has ever run.

**Tech Stack:** PyInstaller (existing), Windows SDK `makeappx.exe`, Pillow (already a dev dependency) for logo sizes, GitHub Actions, pytest.

**Spec:** `doc/source/architecture/adr_0031_windows_store_distribution.rst` (including the 2026-12-19 amendment).

## Global Constraints

- Windows ships **x64 only**; macOS is Apple silicon only (ADR amendment, Architectures).
- Partner Center product type is **MSIX or PWA app**; the name to reserve is exactly `Ænglisc Toolkit`.
- MSIX version is four-part `X.Y.Z.0`, derived from `pyproject.toml` at build time; the manifest is **not** a `bumpversion` target. `-dev.N` versions are rejected.
- The store package is **unsigned** and carries the Partner Center `Publisher` verbatim; the test package's `Publisher` carries the unsigned-package OID, `OID.2.25.311729368913984317654407730594956997722=1`, appended to the same `CN=` value.
- The manifest declares `runFullTrust`, `unvirtualizedResources` (restricted capabilities) and `desktop6:FileSystemWriteVirtualization` = `disabled`. Registry virtualization stays on.
- Release builds run on plain `X.Y.Z` tags or manual dispatch; the Windows build never goes to GitHub Releases.
- Tectonic assets reach the package by copying, not as a Nuitka data directory (relevant to Task 6 only).
- Python code follows `AGENTS.md`: `.venv/bin/ruff`, `.venv/bin/mypy`, `make napoleon-gate`, structlog only in `oeapp/`, Napoleon docstrings and `#:` comments on module globals in non-test code. `scripts/` code follows the same documentation contract.
- Always use `builtin cd` to change directories; bare `cd` is a nested bash function in the maintainer's shell and breaks agent shells (`AGENTS.md`). `/usr/bin/cd` is a separate process and does not change the shell's directory, so do not use it.
- Only Windows 11 is tested. The manifest's `MinVersion` (`10.0.19041.0`) is this plan's pinned floor, not a tested one.

## Review Focus

Failure modes the ADR implies that no task's happy path would exercise, most likely first:

1. A store package built with placeholder or empty identity values (silently produces a package Partner Center rejects, or worse, a wrong identity). Expect a loud failure. Pinned in Task 3.
2. A `-dev.N` or non-`X.Y.Z` project version reaching the manifest. Expect `ValueError`. Pinned in Task 3.
3. The test variant's OID leaking into the store manifest, or the store identity leaking into the test package. Pinned in Task 3.
4. The non-ASCII executable name `Ænglisc Toolkit.exe` in the manifest `Executable` attribute failing at pack or install time. Verified in Task 4 (and Task 5 if it passes pack but fails install).
5. `makeappx` refusing or crawling on a payload of roughly 135,000 files. Verified in Task 4; the answer feeds Task 2's go/no-go.

## File Structure

| File | Responsibility |
|---|---|
| `packaging/msix/AppxManifest.xml.template` (create) | The one manifest template; `$`-style placeholders for identity, version, executable. |
| `scripts/build_msix.py` (create) | Version derivation, manifest rendering, logo generation, `makeappx` invocation, both variants. |
| `tests/test_build_msix.py` (create) | Unit tests for version, rendering and failure modes. |
| `.github/workflows/windows-build.yml` (modify) | Tag trigger, MSIX steps, artifact upload. |
| `tests/test_packaging_tectonic.py` (modify) | Workflow text checks (existing style). |
| `doc/source/runbook/packaging.rst` (modify) | Windows build, test-package install and Store submission instructions. |
| `doc/source/architecture/adr_0031_windows_store_distribution.rst` (modify) | Replace "unverified" items with measured results. |
| `README.md`, `doc/source/overview/installation.rst`, `doc/source/overview/faq.rst` (modify, Task 8) | Windows install instructions once a Store link exists. |

## Task 0: Commit and push the pending cleanup

Prerequisite. The ADR amendment, the macOS x86_64 Tectonic removal, `upx=False`, checksum pinning, the `CREATE_NO_WINDOW` fix and their tests are uncommitted. The CI build in Task 1 runs on what is pushed, so it must include them.

**Files:**
- Commit: `Makefile`, `README.md`, `aenglisc_toolkit.spec`, `assets/tectonic/README.md`, `assets/tectonic/manifest.json`, `doc/source/architecture/adr_0031_windows_store_distribution.rst`, `doc/source/overview/installation.rst`, `doc/source/runbook/packaging.rst`, `oeapp/services/pdf_engine.py`, `scripts/prepare_tectonic_assets.py`, `scripts/verify_tectonic_assets.py`, `scripts/tectonic_checksums.sha256`, `tests/test_packaging_tectonic.py`, `tests/test_pdf_engine.py`, and the deleted `assets/tectonic/binaries/macos/x86_64/.gitkeep`

- [ ] **Step 1: Run the touched tests.** `.venv/bin/pytest tests/test_pdf_engine.py tests/test_packaging_tectonic.py -q` → all pass.
- [ ] **Step 2: With the maintainer's approval, commit in logical groups** (docs/ADR; Tectonic x86_64 removal and checksum pinning; `CREATE_NO_WINDOW` fix with its test; `upx=False`), then push.

## Task 1: Smoke-test the unpackaged PyInstaller build in the Windows 11 Arm VM

Manual. Deliverable: a measured result for every checkbox, recorded in the ADR. Any bug found becomes its own fix before Task 3 starts.

**Files:**
- Modify: `doc/source/architecture/adr_0031_windows_store_distribution.rst` (Consequences, "Still unverified" bullet)

**Interfaces:**
- Consumes: workflow `Windows x64 build` (`.github/workflows/windows-build.yml`), artifact `aenglisc-toolkit-windows-x64`.
- Produces: pass/fail per check, used by Tasks 2, 4, 5 and 6.

- [ ] **Step 1: Run the workflow on the current master.** GitHub → Actions → "Windows x64 build" → Run workflow. Expected: both jobs succeed. In the `tectonic` job's log, confirm the new `shasum -a 256 -c` step ran and printed `OK` for all three files (this is its first run on the Ubuntu runner). If either job fails, fix the build before anything else and note the cause.
- [ ] **Step 2: Move the artifact into the VM.** Download `aenglisc-toolkit-windows-x64`, extract the tarball in a standard-user profile with no dev tools.
- [ ] **Step 3: Run each check and record pass/fail with one line of evidence.**
  - Launches from `Ænglisc Toolkit.exe`; no console window appears.
  - Quickstart: create a project, annotate and translate a sentence, close, reopen, the project is intact.
  - In-app help opens (QtHelp).
  - Network disconnected: PDF export completes and the PDF contains the Old English text and translation (exercises `tectonic.exe`, bundled assets, and the Visual C++ runtime question).
  - A console window does **not** flash during PDF export.
  - Where the database and backups were written (record the path).
- [ ] **Step 4: Record results.** Edit the "Still unverified" bullet so each item is either confirmed or replaced by the observed failure.
- [ ] **Step 5: Commit.**

```bash
git add doc/source/architecture/adr_0031_windows_store_distribution.rst
git commit -m "docs: record the first Windows smoke-test results in ADR 0031"
```

## Task 2: Tectonic bundle pruning spike (time-boxed to one working day)

Output is a go/no-go note, not shipped code. Implementing a pruned bundle needs its own ADR (ADR 0031 amendment, Consequences). Start after Task 1 so the VM is already known to work.

**Files:**
- Create (scratch, not committed): `.cache/prune-spike/` working directory
- Modify: `doc/source/architecture/adr_0031_windows_store_distribution.rst` (Consequences)

**Interfaces:**
- Consumes: the full bundle at `assets/tectonic/bundle/default` (2.9 GB, 134,979 files), `oeapp.services.pdf_engine.tectonic_compile_command`, a fixture project whose export exercises the app's LaTeX template.
- Produces: a decision: **go** (a pruned bundle with at most 5,000 files and 300 MB that `--only-cached` accepts and that passes offline export on macOS and in the VM) or **no-go** (ship the full bundle).

- [ ] **Step 1: Choose and record a method for finding the files an export reads.** Candidate methods: macOS `fs_usage` filtered to the tectonic process; Tectonic's own verbose or debug output; bisecting by removing directories and re-running. Note why the chosen one is trustworthy.
- [ ] **Step 2: Produce the list from a real export** of a fixture project that includes verse, prose, notes and the glossary.
- [ ] **Step 3: Build a pruned directory bundle** from that list, keeping whatever index file `_bundle_has_required_index` requires (`SHA256SUM`). Run the offline export (`--bundle <pruned> --only-cached`) and compare the PDF text to the full-bundle PDF.
- [ ] **Step 4: Repeat in the VM** with the pruned bundle and the Windows binary.
- [ ] **Step 5: Measure file count and size and decide go/no-go against the limits above.** If time-box expires without a pass, the result is no-go.
- [ ] **Step 6: Record the decision** in the ADR Consequences bullet. If go, add a one-line pointer that a new ADR and a follow-up plan own the implementation.
- [ ] **Step 7: Commit.**

```bash
git add doc/source/architecture/adr_0031_windows_store_distribution.rst
git commit -m "docs: record the Tectonic pruning spike result in ADR 0031"
```

## Task 3: MSIX manifest template and `build_msix.py` (TDD)

**Files:**
- Create: `packaging/msix/AppxManifest.xml.template`
- Create: `scripts/build_msix.py`
- Test: `tests/test_build_msix.py`

**Interfaces:**
- Produces (in `scripts/build_msix.py`):
  - `msix_version(project_version: str) -> str`: `"1.4.0"` → `"1.4.0.0"`; raises `ValueError` for anything not exactly `X.Y.Z` digits (including `1.5.0-dev.1`).
  - `Variant` (`enum.StrEnum`): `STORE = "store"`, `TEST = "test"`.
  - `TEST_OID_SUFFIX: str` = `", OID.2.25.311729368913984317654407730594956997722=1"`.
  - `render_manifest(template: str, *, name: str, publisher: str, publisher_display_name: str, version: str, executable: str, variant: Variant) -> str`: raises `ValueError` if `name`, `publisher` or `publisher_display_name` is empty or contains `REPLACE` or `PLACEHOLDER`; appends `TEST_OID_SUFFIX` to `publisher` only for `Variant.TEST`; for `Variant.TEST` also appends `.Test` to `name` so the identities differ.
  - `write_logos(source: Path, destination: Path) -> None`: writes `StoreLogo.png` (50×50), `Square44x44Logo.png` (44×44), `Square150x150Logo.png` (150×150) from `assets/logo.png` using Pillow.
  - `pack(app_dir: Path, manifest: str, output: Path, makeappx: Path) -> None`: stages a copy of `app_dir` plus `AppxManifest.xml` and `Assets/`, runs `makeappx pack /d <stage> /p <output> /o`; raises `RuntimeError` with `makeappx` output on non-zero exit.
  - `find_makeappx() -> Path`: honours env `MAKEAPPX`, then the newest `C:/Program Files (x86)/Windows Kits/10/bin/*/x64/makeappx.exe`; raises `FileNotFoundError`.
  - `main(argv: list[str] | None = None) -> int`: CLI `--app-dir`, `--output-dir`, `--variant {store,test,both}` (default `both`); reads identity from env `MSIX_IDENTITY_NAME`, `MSIX_PUBLISHER`, `MSIX_PUBLISHER_DISPLAY_NAME`, the project version from `pyproject.toml`, and takes `executable` as the single top-level `*.exe` in `--app-dir` (error if there is not exactly one).
- Consumes: `pyproject.toml` `[project].version`, `assets/logo.png`.

- [ ] **Step 1: Write failing tests in `tests/test_build_msix.py`** (load the script with `importlib.util`, as `tests/test_packaging_tectonic.py` does):
  - `test_msix_version_appends_zero`: `msix_version("1.4.0") == "1.4.0.0"`.
  - `test_msix_version_rejects_dev_versions`: `"1.5.0-dev.1"` and `"1.4"` raise `ValueError`.
  - `test_store_manifest_has_the_store_identity_and_no_oid`: rendered store XML contains the given publisher and not `OID.`.
  - `test_test_manifest_adds_the_oid_and_a_distinct_name`: test XML `Publisher` ends with `TEST_OID_SUFFIX` and `Name` ends with `.Test`.
  - `test_render_rejects_placeholder_or_empty_identity`: empty `name`, and a `publisher` containing `PLACEHOLDER`, each raise `ValueError`.
  - `test_manifest_declares_the_required_capabilities`: parse with `xml.etree.ElementTree`; assert `runFullTrust`, `unvirtualizedResources` and `FileSystemWriteVirtualization` = `disabled`; assert no `RegistryWriteVirtualization`.
  - `test_write_logos_makes_the_three_sizes`: a 1024×1024 RGBA source produces three files of the pinned sizes.
  - `test_pack_surfaces_makeappx_failure`: a fake `makeappx` that exits 1 raises `RuntimeError` containing its stderr.
- [ ] **Step 2: Run them; expect failure.** `.venv/bin/pytest tests/test_build_msix.py -v` → FAIL (module or functions missing).
- [ ] **Step 3: Write `packaging/msix/AppxManifest.xml.template`.** Package identity from placeholders; `Resources` `Language="en-us"`; one `Application` with an ASCII `Id="App"` (the `Id` may not contain `Æ`; display names may), `EntryPoint="Windows.FullTrustApplication"`, `Executable` from a placeholder, `Square150x150Logo`/`Square44x44Logo`/`StoreLogo` under `Assets/`; `TargetDeviceFamily Name="Windows.Desktop"` with `MinVersion="10.0.19041.0"`; the `rescap`, `desktop6` and `uap` namespaces with `IgnorableNamespaces="desktop6 rescap"`.
- [ ] **Step 4: Implement `scripts/build_msix.py`** with the signatures above. `render_manifest` does string substitution on `$`-style placeholders (use `string.Template`), nothing else.
- [ ] **Step 5: Run the tests; expect pass.** `.venv/bin/pytest tests/test_build_msix.py -v`.
- [ ] **Step 6: Quality gate.** `.venv/bin/ruff check scripts/build_msix.py tests/test_build_msix.py`, `.venv/bin/mypy scripts/build_msix.py`, `make napoleon-gate` (report only new violations from these files).
- [ ] **Step 7: Commit.**

```bash
git add packaging/msix/AppxManifest.xml.template scripts/build_msix.py tests/test_build_msix.py
git commit -m "build: add the MSIX manifest template and build_msix.py"
```

## Task 4: CI workflow builds both MSIX variants

**Files:**
- Modify: `.github/workflows/windows-build.yml`
- Modify: `tests/test_packaging_tectonic.py` (workflow text checks)

**Interfaces:**
- Consumes: `scripts/build_msix.py` CLI from Task 3; repository **variables** (not secrets; the values are public in the package) `MSIX_IDENTITY_NAME`, `MSIX_PUBLISHER`, `MSIX_PUBLISHER_DISPLAY_NAME`, set by the maintainer from Partner Center (Product management → Product identity).
- Produces: artifacts `aenglisc-toolkit-msix-store` and `aenglisc-toolkit-msix-test` (`.msix` files), retention 7 days.

- [ ] **Step 1: Maintainer creates the Partner Center product and sets the three repository variables.** Manual. Create it as an **MSIX or PWA app**, reserve exactly `Ænglisc Toolkit` (note whether the `Æ` is accepted; if not, pick an ASCII reservation and record it in the ADR), then copy `Package/Identity/Name`, `Publisher` and `PublisherDisplayName` from Product management → Product identity into repository variables `MSIX_IDENTITY_NAME`, `MSIX_PUBLISHER`, `MSIX_PUBLISHER_DISPLAY_NAME`. Done when `vars.MSIX_*` exist.
- [ ] **Step 2: Write failing workflow text tests** in `tests/test_packaging_tectonic.py`: `test_windows_workflow_triggers_on_version_tags` (the file contains a `tags:` filter matching `X.Y.Z` and still contains `workflow_dispatch`), `test_windows_workflow_builds_both_msix_variants` (contains `scripts/build_msix.py` and both artifact names), `test_windows_workflow_passes_identity_from_variables` (contains `vars.MSIX_IDENTITY_NAME`, `vars.MSIX_PUBLISHER`, `vars.MSIX_PUBLISHER_DISPLAY_NAME`). Run; expect FAIL.
- [ ] **Step 3: Edit the workflow.** Add `push: tags: ['[0-9]+.[0-9]+.[0-9]+']` beside `workflow_dispatch`; after the existing build step, run `.venv\Scripts\python scripts\build_msix.py --app-dir "dist\Ænglisc Toolkit" --output-dir msix --variant both` (cmd shell, matching the existing build step) with the three variables in `env`; upload each `.msix` as its own artifact with `if-no-files-found: error`.
- [ ] **Step 4: Run the tests; expect pass.**
- [ ] **Step 5: Dispatch the workflow manually and record whether `makeappx.exe` was found on the runner (the Windows SDK is expected on `windows-2025` but unverified) and, in the ADR Consequences bullet:** whether `makeappx` accepted the 135k-file payload, wall-clock time of the pack step, and the `.msix` size. If it fails or takes more than about an hour, stop and revisit Task 2's go/no-go before continuing. If the `Executable` attribute with `Æ` fails, record it and rename the packaged executable (new decision for the ADR) rather than working around it in the manifest.
- [ ] **Step 6: Commit.**

```bash
git add .github/workflows/windows-build.yml tests/test_packaging_tectonic.py doc/source/architecture/adr_0031_windows_store_distribution.rst
git commit -m "ci: build store and test MSIX packages on version tags"
```

## Task 5: Install and test the MSIX in the Windows 11 Arm VM

Manual. Deliverable: measured answers to the four unverified items.

**Files:**
- Modify: `doc/source/runbook/packaging.rst` (Testing the Windows installer)
- Modify: `doc/source/architecture/adr_0031_windows_store_distribution.rst`

**Interfaces:**
- Consumes: artifact `aenglisc-toolkit-msix-test` from Task 4.

- [ ] **Step 1: Install the test package.** Administrator PowerShell: `Add-AppxPackage -Path .\<file>.msix -AllowUnsigned`. Expected: installs, appears in the Start menu. If it refuses, record the error text.
- [ ] **Step 2: Repeat Task 1's checklist** against the installed app.
- [ ] **Step 3: Check data location and persistence.** Create a project; find where the database lives. Uninstall the package, reinstall it, and confirm the project survives. Then use Settings → Apps → Advanced options → **Reset** and confirm whether the project survives. Record both results.
- [ ] **Step 4: Check `tectonic.exe`** runs from the read-only install directory, and whether it needs the Visual C++ runtime on a clean VM.
- [ ] **Step 5: Update the runbook** "Testing the Windows installer" section with the `-AllowUnsigned` procedure and administrator requirement, and replace the ADR "Still unverified" items with the measured results. If **Reset** loses data, add a task to move data storage outside AppData before submission.
- [ ] **Step 6: Commit.**

```bash
git add doc/source/runbook/packaging.rst doc/source/architecture/adr_0031_windows_store_distribution.rst
git commit -m "docs: record MSIX install-test results and the test-package procedure"
```

## Task 6: `pyside6-deploy` comparison build (after Task 1 passes)

Optional comparison, not a blocker for the Store path. Skipped entirely if Task 1 finds bugs that need fixing first.

**Files:**
- Modify: `.github/workflows/windows-build.yml` (a second job, `windows-nuitka`)
- Modify: `doc/source/architecture/adr_0031_windows_store_distribution.rst`

**Interfaces:**
- Consumes: `pyproject.toml` pinned dev dependencies; the spike branch `spike/nuitka-macos` for the launcher `aenglisc_toolkit.py` and Nuitka settings.
- Produces: a comparison (build time, folder size, startup, antivirus result, passes Task 1's checklist) recorded in the ADR.

- [ ] **Step 1: Add the job.** Cherry-pick the root launcher `aenglisc_toolkit.py` and the pinned Nuitka dependency from `spike/nuitka-macos` (compiling `oeapp/main.py` directly lets `oeapp/types.py` shadow the stdlib `types` module). Put `dumpbin` on `PATH` (for example `ilammy/msvc-dev-cmd`), run `pyside6-deploy --no-install`, then copy `assets/tectonic` into the output folder after the build. Do not pass it as a Nuitka data directory.
- [ ] **Step 2: Run it once** and download the artifact.
- [ ] **Step 3: Run Task 1's checklist on it in the VM** and note whether Windows Defender flags it.
- [ ] **Step 4: Record the comparison** in the ADR. The decision to switch tools is a separate ADR change, not part of this plan.
- [ ] **Step 5: Commit.**

```bash
git add .github/workflows/windows-build.yml doc/source/architecture/adr_0031_windows_store_distribution.rst
git commit -m "ci: add a pyside6-deploy comparison job for Windows"
```

## Task 7: Store submission

Manual. Gated on Tasks 1, 4 and 5 passing.

**Interfaces:**
- Consumes: artifact `aenglisc-toolkit-msix-store`.

- [ ] **Step 1: Upload the store `.msix` to Partner Center** as a new submission for the reserved product. Visibility: hidden from search, available by direct link.
- [ ] **Step 2: Complete the listing** from the appendix below (description, screenshots, age rating, support contact) and answer any justification prompt for `runFullTrust` and `unvirtualizedResources` (the user data must survive uninstall and Reset).
- [ ] **Step 3: Wait for certification.** Record turnaround time, any rejection reasons, and whether the Store accepted the `runFullTrust` and `unvirtualizedResources` declarations, in the ADR Consequences. Answer any other form prompts (for example a privacy policy URL) if the form asks.
- [ ] **Step 4: Install from the Store link on the maintainer's son's x64 desktop** and run Task 1's checklist, including offline PDF export. This is the native x64 check.
- [ ] **Step 5: Make the listing public** only after Step 4 passes.

## Task 8: Documentation once a Store link exists

**Files:**
- Modify: `README.md` (Installation → "Windows and Linux")
- Modify: `doc/source/overview/installation.rst` (platform note and a Windows install section)
- Modify: `doc/source/overview/faq.rst` (where the Windows install problems go)
- Modify: `doc/source/runbook/packaging.rst` (Distribution)

- [ ] **Step 1: Replace "builds are planned" with the Store link and a one-line statement that the app is tested on Windows 11 x64 (Arm PCs run it through emulation; the package's minimum is the manifest `MinVersion`).** Do this only after Task 7 Step 5. Do not claim Windows 10.
- [ ] **Step 2: Add the installation steps** (Store → Get) and a note that updates arrive through the Store.
- [ ] **Step 3: Add the Reset warning** to the FAQ only if Task 5 Step 3 showed Reset deletes data.
- [ ] **Step 4: Check the Sphinx build** with `make -C doc html` (or the project's doc target) and fix warnings in the files touched.
- [ ] **Step 5: Run the quality gate and `graphify update .`, then commit.**

```bash
git add README.md doc/source/overview/installation.rst doc/source/overview/faq.rst doc/source/runbook/packaging.rst
git commit -m "docs: document the Windows Store install"
```

## Appendix: Store listing draft and submission checklist

Draft text for Task 7. Field names and limits below are from memory of Partner Center, so check each against the live form. Facts in the text were checked against the repository and the Task 1–5 results.

### Submission settings

| Field | Proposed value | Note |
|---|---|---|
| Product type | MSIX or PWA app | Already reserved as `Ænglisc Toolkit` (identity name `StewardSpark.ngliscToolkit`). |
| Price | Free | |
| Markets | All offered | The app collects nothing, so there is no per-market data question. |
| Visibility | Hidden from search, available by direct link | Switch to public only after the x64 check (Task 7 Step 5). |
| Category | Education (a language or reference subcategory if offered) | Check on the form. |
| Age rating | Answer the IARC questionnaire: no violence, no purchases, no online interaction, no user-to-user sharing, no location | The app ships no source texts; users bring their own. Expect the lowest rating. |
| Privacy policy URL | `https://aenglisc-toolkit.readthedocs.io/en/latest/privacy.html` | Open it first to confirm Read the Docs has rebuilt. |
| Support contact | `https://github.com/cmalek/aenglisc_toolkit/issues` | The account contact email in Partner Center is separate and stays private. |
| Website | `https://aenglisc-toolkit.readthedocs.io` | |
| Copyright and trademark | `© 2026 Steward & Spark` | Confirm the holder you want shown. The project is MIT licensed. |
| Minimum OS | Leave the package's value (`MinVersion` 10.0.19041.0) | Only Windows 11 is tested. The listing text says Windows 11 and never mentions Windows 10. |
| Disk space | Measure the installed size on the clone VM and enter it | The install is a few GB (the macOS app is 3.3 GB). Do not guess. |

### Store listing text (en-us)

**Name:** Ænglisc Toolkit

**Short description:** A workbench for translating Old English: annotate every word, keep your notes and translation together, and export a typeset PDF.

**Description:**

> Ænglisc Toolkit is a desktop workbench for people translating Old English (Anglo-Saxon). It does not translate or annotate for you. Every reading, case ending and glossed root is your decision, and the app keeps the source text, your morphological analysis and your Modern English translation in one place, in step with each other.
>
> **Annotate**
> - Token-by-token morphological annotation: part of speech, case, number, gender, declension or verb class, and more.
> - Multi-word idioms annotated as one unit.
> - Notes anchored to spans of words.
> - Finish a word when you are ready: tag the part of speech now and return for the rest later.
>
> **Reuse your work**
> - Remembered annotations: teach the app your reading of a recurring word once and apply it everywhere.
> - Presets: save a set of annotation choices and apply it in one step.
>
> **Read and proof**
> - A side-by-side Old English and Modern English view of the whole project.
> - Search across the text, your annotations and your translation.
> - Autosave, undo and redo, and automatic backups.
>
> **Publish and share**
> - Typeset PDF export with footnotes and a generated glossary of every annotated form. It works offline.
> - Word (DOCX) export.
> - Project files you can send to a colleague or move to another computer.
>
> **Private by design.** There are no accounts, no tracking and no update checks. Your projects stay in a folder on your computer. See the privacy policy for what the app stores.
>
> Requires Windows 11. Free and open source (MIT).

**What's new in this version (1.4.0):** First release on the Microsoft Store: new light, dark and System themes, one toolbar with a Chapter and Section breadcrumb, a redesigned menu bar, and Junicode for Old English text. *(Reuse the changelog wording for later versions.)*

**Search terms (up to 7, each short):** Old English, Anglo-Saxon, translation, morphology, annotation, linguistics, philology

### Screenshots

At least one is required; four is a good set. PNG, landscape. The Store's exact size limits go on the form.

- The existing documentation screenshots under `doc/source/_static/` are **macOS window captures**, so the title bar and menus are macOS. Two options: (a) retake the four below on the Windows 11 clone VM with the app running (preferred: the listing then shows the product the buyer gets); (b) use the macOS captures and accept that. This is a decision for the maintainer.
- Suggested set: `screenshot-themes.png` (both themes, 2674×2012), `screenshot-annotation-sidebar.png` (2674×2012), `screenshot-full-translation.png` (2400×1664), `screenshot-heading-pdf.png` (the typeset PDF, 2716×1156).
- App tile and logo images: the package already carries `StoreLogo.png`, `Square44x44Logo.png` and `Square150x150Logo.png` made from `assets/logo.png` (1024×1024). If the form asks for a separate 300×300 tile, resize the same logo.

### Notes for certification

Paste into "Notes for certification" and the restricted-capability justification prompts.

> No account, sign-in or network connection is needed. Launch the app: the New Project dialog opens. Enter any title, paste a few lines of Old English (for example: "Hwæt! We Gardena in geardagum, þeodcyninga, þrym gefrunon") and click OK. Select a word and press Enter to open the Annotate dialog. Use File → Export to make a PDF, which works offline using a bundled typesetting engine.
>
> **runFullTrust:** this is a Qt (PySide6) desktop application packaged with the Desktop Bridge. It launches its bundled typesetting engine (tectonic.exe) as a child process to produce PDF files and reads and writes files the user chooses, so it cannot run inside an app container.
>
> **unvirtualizedResources:** the app keeps a student's research projects in a local database, with automatic backups, under %LOCALAPPDATA%\Ænglisc Toolkit. That data must survive updates, uninstall and Windows' Reset, so file-system write virtualization is disabled for the package. Registry virtualization is not changed. The app makes no network connections.

### Checklist

Before uploading:
- [ ] Privacy policy URL loads (Read the Docs has rebuilt).
- [ ] The three `MSIX_*` repository variables hold the real Partner Center values (they do as of 2026-12-19).
- [ ] The latest `master` Windows build is green and `aenglisc-toolkit-msix-store` is from it. Download it (1.67 GB).
- [ ] Decide the screenshot option (retake on Windows, or reuse the macOS captures) and prepare four images.
- [ ] Measure the installed size on the clone VM.

In Partner Center:
- [ ] Pricing and availability: free, visibility hidden, markets as above.
- [ ] Properties: category, privacy policy URL, support URL, system requirements.
- [ ] Age ratings: complete the IARC questionnaire.
- [ ] Packages: upload the store `.msix`. If validation rejects the package, copy the exact message into the ADR.
- [ ] Store listing: paste the text above, add the screenshots.
- [ ] Submission options: paste the certification notes and capability justifications.
- [ ] Submit. Record the submission time.

After submission:
- [ ] Record the certification result and turnaround in ADR 0031, including whether `runFullTrust` and `unvirtualizedResources` were accepted and any rejection reason.
- [ ] Install from the Store link on the x64 desktop and run Task 1's checklist, with the network off if it can be done safely.
- [ ] Only then make the listing public (Task 7 Step 5) and do Task 8.

## Out of scope

- A pruned-bundle implementation (own ADR and plan if Task 2 says go).
- A native Windows ARM64 build and any Intel Mac build (ADR amendment, Architectures).
- Automated Store submission through Partner Center's API.
- Switching the macOS build to `pyside6-deploy` (a guard-bypass spike on `spike/nuitka-macos` is a separate, unapproved experiment).
- Apple notarization or a Developer ID. The macOS DMG stays a local build attached to the GitHub Release (ADR amendment, Release flow); explicit ad-hoc `codesign` is optional and not scheduled here.
