ADR 0031: Distribute the Windows app through the Microsoft Store
================================================================

:Status: Accepted (amended 2026-12-19)
:Date: 2026-12-08

Context
-------

Students use their own Windows computers and need to install Ænglisc
Toolkit without bypassing a Windows security warning. The maintainer uses
an Apple Silicon Mac and wants to avoid a paid code-signing certificate.
The app includes a Python and Qt runtime and the Tectonic assets for
offline PDF export.

Decision
--------

Build the x64 PyInstaller application on a GitHub-hosted Windows runner.
Use a workflow artifact to retrieve the build for testing.
Package the complete build directory as MSIX and submit it to the
Microsoft Store for certification. Microsoft signs the certified MSIX
package. Make the free app publicly discoverable in the Store and give
students the direct link.

Use a clean Windows 11 Arm VM on the Mac for interactive tests and check
the Store install on a native x64 Windows PC before sharing the link
with the class. The :doc:`packaging runbook </runbook/packaging>` describes
the installer checks.

Consequences
------------

- The maintainer needs a verified Partner Center developer account and
  must pass Store certification before distributing to students.
- Test that the MSIX app can write its database, run the bundled PDF
  engine offline, and preserve projects across Store updates. Verify
  backup and restore outside the package before students rely on it.
- The package identity becomes part of how Windows recognizes later
  releases as updates.

Amendment (2026-12-19): packaging scope
---------------------------------------

The decision above stands. This amendment fixes the architectures, the
build and release flow, the Windows data location, and the macOS trust
model, which the original text left open.

Decision
~~~~~~~~

- **Architectures.** Windows ships x64 only. Windows 11 on Arm runs the
  x64 package under emulation, so a native ARM64 build waits until Arm PCs
  are common among students. macOS ships Apple silicon only; Intel Macs
  are no longer built or supported. macOS 26 supports only four Intel
  models and is the last release to support Intel, so few current Macs are
  affected. Intel Macs still on macOS 15 or earlier get no build.
- **Partner Center product type.** Create the product as an
  **MSIX or PWA app**. The **EXE or MSI app** type hosts a package the
  publisher must sign itself, which is the paid-certificate route this ADR
  rejects. Reserve the exact name "Ænglisc Toolkit" when creating the
  product. Copy the three identity values from
  **Product management → Product identity** (``Package/Identity/Name``,
  ``Publisher`` and ``PublisherDisplayName``) into the manifest template.
  Confirm that the reservation accepts the ``Æ`` before building around it.
- **MSIX build.** The Windows workflow packs the PyInstaller output with
  ``makeappx.exe`` from a checked-in ``AppxManifest.xml`` template. The
  Store accepts an unsigned MSIX and signs it, so the Store upload needs
  no certificate. The workflow derives the four-part MSIX version
  (``X.Y.Z.0``; the Store reserves the last part) from ``pyproject.toml``
  at build time, so the manifest is not a ``bumpversion`` target.
  Release builds use plain ``X.Y.Z`` tags; a ``-dev.N`` version cannot be
  an MSIX version.
- **Windows data location.** By default a packaged desktop app's AppData
  writes go to a private per-package copy that Windows removes when the app
  is uninstalled. The projects, remembered annotations and automatic
  backups all live under ``QStandardPaths`` (ADR 0016), so an uninstall,
  or a student clicking **Reset** in Windows Settings while troubleshooting,
  would otherwise destroy them. The manifest therefore declares
  ``desktop6:FileSystemWriteVirtualization`` as ``disabled`` and the
  ``unvirtualizedResources`` restricted capability. Microsoft documents that
  unvirtualized AppData writes are visible outside the package and are not
  cleaned up on uninstall. Registry virtualization stays on: the only
  registry data is ``QSettings`` (window state and preferences), whose loss
  on uninstall is harmless. The Store submission may ask for a justification
  for this restricted capability, as it does for ``runFullTrust``.
- **Release flow.** A version tag, or a manual dispatch, triggers the
  Windows workflow, which uploads the MSIX as an artifact. The maintainer
  uploads it to Partner Center by hand; the automated submission API needs
  an Azure AD app registration that one free app does not justify. The
  macOS DMG stays a local build on the maintainer's Apple silicon Mac and
  is attached to the GitHub Release. The MSIX goes to the Store only.
  Every Windows release, hotfixes included, goes through Store
  certification, while a macOS DMG ships immediately. A bad Windows release
  is replaced by submitting a fixed one, not rolled back, so the two
  platforms can run different versions for a while.
- **macOS trust.** The app is not signed with an Apple Developer ID and is
  not notarized, because the $99 yearly fee is not justified for one free
  app. The build may ad-hoc sign the bundle (free; Apple silicon requires
  at least that). Students approve the first launch once under
  **System Settings → Privacy & Security → Open Anyway**, as the README
  and installation guide describe; the maintainer has followed that
  procedure from the released DMG. Homebrew does not offer a way around
  this. Homebrew announced that casks failing Gatekeeper checks lose
  support on 2026-09-01 and is deprecating ``--no-quarantine``; a personal
  tap can list an unsigned cask, but Homebrew cannot strip the quarantine
  flag from it, so students would see the same prompt.
- **Testing.** Smoke-test the unpackaged PyInstaller folder in the
  Windows 11 Arm VM before any MSIX work, so Windows bugs are separated from
  packaging bugs. To test the package, the workflow builds a second,
  test-only MSIX whose manifest ``Publisher`` carries the special OID value
  Microsoft documents for unsigned packages. Install it in the VM with
  ``Add-AppxPackage -AllowUnsigned`` from an administrator PowerShell
  (Windows 11 only; it installs for all users). It has a different identity
  from the Store package, so it never replaces or updates it. No
  certificate is needed. The pre-release check on native x64 hardware
  runs on a maintainer-supplied x64 desktop, with the Store listing hidden
  from search and shared by direct link. Wine and Porting Kit are not used:
  they test Wine rather than Windows and cannot install an MSIX.
- **Build tool order.** The first Windows smoke test uses the existing
  PyInstaller workflow, so a failure cannot be a Nuitka failure. A
  ``pyside6-deploy`` job comes second, and the two builds are compared.
  The QtSql guard that blocks ``pyside6-deploy`` on macOS (PYSIDE-2835)
  checks ``sys.platform == "darwin"`` and does not apply on Windows. On
  Windows the tool needs ``dumpbin`` on ``PATH``, and the Tectonic assets
  are copied in after the build rather than passed to Nuitka as a data
  directory. Whether Nuitka output draws antivirus false positives is
  unverified.
- **Console window.** Tectonic is a console-subsystem program launched by a
  windowed app. The blocking ``compile_latex_with_tectonic`` path passes
  ``CREATE_NO_WINDOW`` to ``subprocess.run`` so no console flashes. The GUI
  path uses ``QProcess``, which Qt creates without a console when the
  parent has none; confirm this in the VM.
- **Supply-chain pinning.** ``make tectonic-assets`` verifies the two
  Tectonic archives and the offline bundle against SHA-256 values in
  ``scripts/tectonic_checksums.sha256`` right after downloading. The
  bundle comes from a third-party host, and without pinning the manifest
  would hash whatever arrived. The values were taken from the archives
  already in use, so they pin the current files but do not prove those
  files were genuine; changing ``TECTONIC_VERSION`` or the bundle URL means
  updating that file.
- **Spec change.** Set ``upx=False`` in ``aenglisc_toolkit.spec``. UPX
  compression of Qt DLLs on Windows causes crashes and antivirus false
  positives.

Consequences
~~~~~~~~~~~~

- First smoke test (2026-12-19, workflow run on ``master``, unpackaged
  PyInstaller build in a Windows 11 Arm VM under x64 emulation). The build had
  never run and failed four times in CI before it passed, each a bug that was
  already present: ``setup-uv`` and ``install-qt-action`` have no floating
  major tags; ``aqtinstall`` 3.3.0 cannot read the Qt 6.12 repository layout
  (CI no longer installs Qt, and ships the committed QtHelp assets); and the
  Tectonic bundle holds both ``Cherokee.tfm`` and ``cherokee.tfm``, which
  collide on Windows (the prepare step now drops the lowercase one). In the VM,
  confirmed: the app launches, a project can be created, annotated, closed and
  reopened intact, in-app help opens, backups are listed, and PDF export
  produces output that looks the same as on macOS. Found and fixed: on
  Windows 11 Arm the emulated x64 app reports ``ARM64``, so the engine looked
  for a missing ``arm64`` Tectonic; it now falls back to the bundled x64
  binary. Data, backups and the database are written to
  ``%LOCALAPPDATA%\Ænglisc Toolkit`` on an unpackaged install, which is the
  baseline for the MSIX comparison.
- The bundled Tectonic offline bundle is about 2.9 GB in 134,979 loose
  files. As an MSIX that is likely to make packing, Store download and
  installation slow, and Defender scans every file at install. The macOS
  DMG is 1.5 GB, close to GitHub's 2 GiB limit for a release asset. A
  pruning spike (2026-12-19) **succeeded**: a pruned bundle of 472 files and
  24 MB (against 134,979 files and 2.9 GB) passed offline-mode (``--only-cached``)
  PDF export of both real fixture projects in ``texts/`` (The Seafarer and The
  Story of Cædmon) and a stress document, on macOS arm64 with a cold Tectonic
  cache and in the Windows 11 Arm VM with the Windows ``tectonic.exe``. On macOS
  the extracted text and embedded fonts matched the full-bundle PDFs exactly; in
  the VM the maintainer saw no visual difference.

  Method: Tectonic's own ``--makefile-rules`` dependency list, taken on a cold
  cache so the first-run format build is included, unioned over the fixtures and
  a stress document (bold italic, footnotes, ``\S``, ASCII escapes, an
  accent-on-every-vowel matrix, raw Unicode letters), plus the whole Latin
  Modern T1 family (``ec-lm*.tfm``, ``lm*.pfb``) because font shapes combine
  freely. The stress document exposed a real gap in the fixture-only list (bold
  italic, ``ec-lmbxi10``), which is why the family is included. Raw ``ƿ``, ``ȝ``
  and similar produce "Missing character" warnings with the full bundle too, so
  that is not a pruning effect. A Fontconfig "Cannot load default config file"
  warning appears in the VM with both bundles and is unrelated to pruning.

  Remaining risk: a TeX feature outside the fixtures and the stress document
  could need a file that is not in the pruned set. Export would then fail with
  an explicit "not loadable" error, not silently. The pruned bundle is not
  shipped yet: doing so needs its own ADR and plan (a repeatable generation
  script and corpus, a regression test that exports the fixtures against the
  pruned bundle, and a decision on how ``prepare_tectonic_assets.py`` and the
  checksum pins change).
- MSIX build and install results (2026-12-19). The CI runner (``windows-2025``)
  has ``makeappx.exe`` (10.0.26100). Packing both variants took 6 min 25 s and
  produced two 1,589 MB ``.msix`` files (about 141,000 payload files). Packing
  failed twice first. ``makeappx`` rejected ``[Content_Types].xml`` and the
  ``_rels`` relationship parts (``0x8007007b``), which python-docx ships in an
  unused ``docx/templates/default-docx-template`` folder; ``build_msix.py`` now
  leaves those reserved names out of the payload. A bisect with ``makeappx``
  on the real payload found exactly those three files. Probes ruled out a file
  count limit (150,000 files pack) and the ``Æ`` in the executable name
  (``Ænglisc Toolkit.exe`` packs and runs). Partner Center issued the identity
  name ``StewardSpark.ngliscToolkit``: it dropped the ``Æ``, so the identity name
  must be ASCII (the listing name can still contain it). The publisher display
  name ``Steward & Spark`` contains ``&``, so ``build_msix.py`` XML-escapes
  identity values.

  In a clone of the Windows 11 Arm VM, the unsigned test variant
  (``StewardSpark.ngliscToolkit.Test``, OID publisher suffix, ``SignatureKind``
  ``None``) installed for the maintainer's account with ``Add-AppxPackage
  -AllowUnsigned`` in 2 min 9 s, and launched from
  ``C:\Program Files\WindowsApps\...``. With ``FileSystemWriteVirtualization``
  disabled the app wrote to the real ``%LOCALAPPDATA%\Ænglisc Toolkit`` and
  opened the existing database; the package's ``LocalCache`` stayed empty.
  ``Reset-AppxPackage`` and then ``Remove-AppxPackage`` left the database
  (identical SHA-256), a marker file and all four backups in place, and a
  reinstall opened the same data. A PDF export from the packaged app worked, so
  ``tectonic.exe`` runs from the read-only install directory (the maintainer
  judged the output good; it was not diffed against the macOS PDF). The
  consequence to accept: uninstalling the app does not remove its data, and
  Windows' "Reset" does not reset it.
- Still unverified: PDF export with the network disabled (the attempt to disable the VM's adapters
  rebooted it; export runs Tectonic with ``--only-cached``, so it should not
  need the network); whether a console window flashes during export; whether
  ``tectonic.exe`` needs the Visual C++ runtime (the VM may already have it, so
  a machine without it is untested); whether the Store accepts the
  ``runFullTrust`` and ``unvirtualizedResources`` capability declarations
  (Partner Center review decides); and the signed Store package itself, which
  nobody has installed. The VM is Windows on Arm, so no native x64 machine has
  run the build yet.
- Native Arm64 Windows users and Intel Mac users have no native build.
  The Windows x64 package covers Arm PCs through emulation.

Alternatives considered
-----------------------

A direct-download setup executable can be simpler to publish, but a new
download can trigger SmartScreen even with a valid signature. Submitting
an EXE or MSI to the Store also requires the publisher to sign it.

Related
-------

- :doc:`adr_0016_qstandardpaths_app_data`
- `Microsoft Store developer registration
  <https://learn.microsoft.com/en-us/windows/apps/publish/whats-new-individual-developer>`_
- `Microsoft Store distribution options
  <https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/choose-distribution-path>`_
- `Microsoft Store visibility options
  <https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/visibility-options>`_
- `Flexible virtualization for packaged apps
  <https://learn.microsoft.com/en-us/windows/msix/desktop/flexible-virtualization>`_
- `Installing an unsigned MSIX for testing
  <https://learn.microsoft.com/en-us/windows/msix/package/unsigned-package>`_
- `Homebrew's removal of --no-quarantine for casks
  <https://github.com/Homebrew/brew/issues/20755>`_
- `SmartScreen reputation for Windows app developers
  <https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation>`_
