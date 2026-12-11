ADR 0031: Distribute the Windows app through the Microsoft Store
================================================================

:Status: Accepted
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
- `SmartScreen reputation for Windows app developers
  <https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation>`_
