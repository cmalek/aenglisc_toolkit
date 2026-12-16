<h1 align="center">
    <picture>
        <source media="(prefers-color-scheme: light)" srcset=".github/aenglisc-toolkit.png">
        <source media="(prefers-color-scheme: dark)" srcset=".github/aenglisc-toolkit-inverse.png">
        <img width="640" src=".github/aenglisc-toolkit.png" alt="Ænglisc Toolkit">
    </picture>
</h1>
<p align="center">
    <a href="https://github.com/cmalek/aenglisc_toolkit/actions/workflows/tests.yml">
        <img src="https://github.com/cmalek/aenglisc_toolkit/actions/workflows/tests.yml/badge.svg" alt="Tests">
    </a>
    <a href="https://codecov.io/gh/cmalek/aenglisc_toolkit">
        <img src="https://codecov.io/gh/cmalek/aenglisc_toolkit/graph/badge.svg" alt="Coverage">
    </a>
    <!-- bumpversion rewrites the version below on each release (see .bumpversion.cfg) -->
    <a href="https://github.com/cmalek/aenglisc_toolkit/releases">
        <img src="https://img.shields.io/badge/release-1.3.1-blue" alt="Latest release">
    </a>
    <a href="https://aenglisc-toolkit.readthedocs.io">
        <img src="https://img.shields.io/badge/docs-readthedocs-informational" alt="Documentation">
    </a>
</p>

__A desktop workbench for translating Old English, built for the people doing the translating.__

You may already be an experienced Old English scholar, or you may be just
learning the language. Either way, you don't need software that guesses at
grammar for you. You need one place to keep the source text, your
morphological analysis and your translation in step with each other, without
losing your place in a 3,000-line poem.

Ænglisc Toolkit is that place. It doesn't auto-translate and it doesn't
auto-annotate: every reading, every case ending, every glossed root is a
decision you make. The app holds all of it together, searchable, exportable
and undoable, while you do the linguistics.

📖 __Documentation__: <https://aenglisc-toolkit.readthedocs.io>

![Main window in the light and dark themes](doc/source/_static/screenshot-themes.png)

*The main window, in its light and dark themes.*

## 🔥 Why Ænglisc Toolkit

- ✍️ __You stay in charge.__ No machine guesses, no silent auto-tagging.
  Every annotation is yours, so the finished analysis is one you can defend.
- ⌨️ __Built for flow.__ Keyboard shortcuts for every part of the annotation
  form, so you are not reaching for the mouse in the middle of a sentence.
- 🧩 __Finish a token when you're ready.__ Tag just the part of speech now,
  come back for case, number and gender later. Nothing forces you to
  complete a token in one pass.
- 🛟 __Your work is safe.__ Autosave, undo/redo and automatic backups mean a
  slip of the mouse never costs you a session.
- 📄 __Output you can hand in.__ Typeset PDF, Word, or a project file a
  colleague can open.

## ✨ Features

### Annotate

- __Token-by-token morphological annotation.__ Part of speech, case, number,
  gender, declension or verb class, and more.
- __Multi-word idioms.__ Annotate a phrase as one unit when the meaning lives
  in the phrase, not the head word.
- __Notes anchored to word spans.__ Record the scholarly aside without
  breaking the reading flow.

### Reuse your own work

- __Remembered annotations.__ Teach the app your reading of a recurring word
  once, then apply it everywhere, per project or globally.
- __Presets.__ Save a set of annotation choices and apply it in one step.

### Read and proof

- __Full Translation window.__ A side-by-side Old English and Modern English
  reading view of the whole project, for proofing or presenting your work.
- __Search__ across the text, your annotations and your translation.

### Publish and share

- __Publication-quality PDF export.__ LaTeX-typeset and footnoted, with an
  auto-generated glossary of every annotated form.
- __DOCX export__ for workflows that live in Word.
- __JSON project export and import.__ Share a project with a colleague, or
  move your work between machines.

## 🚀 Installation

### macOS (recommended)

1. Download the latest `.dmg` from the
   [Releases page](https://github.com/cmalek/aenglisc_toolkit/releases).
2. Open it and drag **Ænglisc Toolkit** into your **Applications** folder.
3. Launch it from **Applications**.

No Python, `git` or command line needed. Both Apple Silicon and Intel Macs
are supported.

> The app is not signed with an Apple Developer ID, so the first launch may
> trigger a Gatekeeper warning. Try to open it once, then go to
> **System Settings → Privacy & Security** and click **Open Anyway**. You
> only need to do this once.
>
> If **Open Anyway** is not available, see the [FAQ](https://aenglisc-toolkit.readthedocs.io/en/latest/overview/faq.html) for alternative steps.

### Windows and Linux

Builds are planned but not available yet. In the meantime you can
[run from source](#from-source).

### From source

You need Python 3.13 or later, [uv](https://docs.astral.sh/uv/) and `git`.

```bash
git clone https://github.com/cmalek/aenglisc_toolkit.git
cd aenglisc_toolkit
uv sync
source .venv/bin/activate
python -m oeapp.main
```

The full install guide, including a first-timer's introduction to the
terminal, is in the
[installation docs](https://aenglisc-toolkit.readthedocs.io/en/latest/overview/installation.html).

## 🧭 Getting started

On first launch the **New Project** dialog opens. Paste in your Old English
text, and start annotating. The
[quickstart](https://aenglisc-toolkit.readthedocs.io/en/latest/overview/quickstart.html)
walks through your first project from import to export.

## 🛠️ Contributing

Bug reports, ideas and pull requests are welcome. Start with the
[contributing guide](doc/source/runbook/contributing.rst) and the
[coding standards](doc/source/runbook/coding_standards.rst). To build a
standalone `.app` and `.dmg`, see
[packaging](doc/source/runbook/packaging.rst).

## 📜 License

[MIT](https://opensource.org/license/MIT)
