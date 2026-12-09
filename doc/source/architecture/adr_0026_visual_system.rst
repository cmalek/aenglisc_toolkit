.. _adr_0026_visual_system:

=====================================================================
ADR 0026: Own the visual system: palette, fonts, one stylesheet
=====================================================================

:Status: Accepted
:Date: 2026-12-06

Context
=======

The Scriptorium redesign (dark and light) needs a specific palette: an amber
accent, ten part-of-speech hues, five case hues, three number hues, and
chip, divider and card colors. Today ``oeapp/ui/theming.py`` hands theming to
the third-party ``qt_themes`` package, which offers two fixed palettes
(``nord`` and ``modern_light``) and no way to add roles. ``qt_themes`` also
sets the **Fusion** style, so the app is already on Fusion. On top of it sit
47 ``setStyleSheet`` calls in 13 files (``token_details_sidebar.py`` has 18,
``full_translation_window.py`` and ``main_window.py`` 5 each), some built
from palette colors at build time, plus an unreferenced
``oeapp/themes/default.qss``. Trello card #124 counts 45; the difference is
the count date.

Colors are also baked outside the stylesheet:

- Highlight colors are static class constants on ``AnnotationLookupsMixin``
  (``POS_COLORS``, ``CASE_COLORS``, ``NUMBER_COLORS``,
  ``IDIOM_HIGHLIGHT_COLOR``, ``SEARCH_COLOR``), identical in both themes;
  ``HighlightStyle.source`` resolves them by ``getattr``
  (``highlight_layers.py``).
- ``ThemeMixin.reddish`` hardcodes ``#73391d`` and ``ThemeMixin.is_dark_theme``
  guesses from the base color's lightness.
- ``highlighting.py`` (two places), ``sentence_card.py`` (``flash_added``)
  and ``dialogs/settings.py`` read ``QSettings("theme/name")`` and compare it
  to ``"dark"``; the settings combo offers only dark and light.
- Live theme refresh runs through ``MainWindow.refresh_theme_dependent_widgets``,
  ``ProjectWorkspace.refresh_theme_colors``, ``SentenceCard.refresh_theme``
  and ``HelpCenterDialog.refresh_theme``. ``FullTranslationWindow`` is not
  refreshed on a theme switch at all.

Trello card #124 already asks for: one ``.qss`` file for small local
adjustments, ``QPalette`` roles for colors, one theme module, and no inline
string-built style sheets outside it. Qt's documentation describes style
sheets as a tool for small local adjustments, not for switching themes. The
design brief proposes one QSS template filled from the palette. A separate
System, Light and Dark card touches the same module and is done together.

``assets/DOE.ttf`` (since replaced by Junicode, see the Amendment below; family "DOE", covering every Old English codepoint
probed, including U+2003, U+2005, wynn, macron and dotted letters) is in the
repository and the PyInstaller spec, but ``application.py``'s ``FONTS`` list
does not register it and nothing in ``oeapp/`` uses it. The Old English face
today is Anvers. No Inter font file is in the repository. ``FONTS`` also names
``Anvers-SemiBold.ttf`` while the file is ``Anvers-Semibold.ttf``, which only
works on a case-insensitive filesystem. PySide6 is 6.12, which provides
``QStyleHints.colorScheme``, ``colorSchemeChanged`` and ``setColorScheme``.

Decision
========

D1 — Drop ``qt_themes``; the app owns its palette
-------------------------------------------------

``theming.py`` defines a frozen ``Palette`` dataclass holding every color in
the brief's dark and light tables (core roles, positive, danger, accent, and
the highlight categories). It stays in ``oeapp.ui.theming``: a theme is not a
persisted model, and ``HighlightStyle`` already sets the precedent for UI
dataclasses; the exception to the "dataclasses live in ``oeapp.models``" rule
is recorded here. ``qt_themes`` is removed from ``pyproject.toml``, its mypy
override (``qt_themes.*``) and the ``collect_data_files('qt_themes')`` line
in ``aenglisc_toolkit.spec``.

D2 — Standard roles go to ``QPalette``; the rest stay on ``Palette``
--------------------------------------------------------------------

The theme module maps window, base, alternate base, text, button, button
text, highlight, highlighted text, tooltip and placeholder onto a
``QPalette`` and sets it on the application. Because ``qt_themes`` no longer
does it, the module calls ``QApplication.setStyle("Fusion")`` explicitly once.
Colors with no ``QPalette`` role (chip, divider, accent, positive, danger, the
highlight categories) are read from ``Palette`` through the theme module,
never copied into widget code. Existing ``palette(text-muted)`` and
``palette(border)`` references in stylesheets are not valid QSS roles (they
are silently ignored today) and are replaced with real ``Palette`` values.

D3 — One stylesheet, rendered once, application-wide
-----------------------------------------------------

``oeapp/themes/default.qss`` becomes a template. It carries radii, padding,
borders, the flat ``QComboBox`` and the button variants
(``QPushButton[variant="primary"|"secondary"|"danger-text"]``). Where a
color is unavoidable it is a placeholder filled from ``Palette``. The theme
module renders it and calls ``QApplication.setStyleSheet`` once per theme
change. Nothing else in the code base calls ``setStyleSheet``. Rules for the
template:

- No ``font`` rules: a QSS font overrides ``setFont`` in code.
- Flat ``QComboBox``, ``QCheckBox`` and ``QSpinBox`` lose their native arrows
  once a border is styled, so their ``::down-arrow`` and ``::indicator``
  images are generated per theme from ``Palette`` (SVG text rendered at
  theme-apply time).
- A widget that changes its ``variant`` property calls ``unpolish`` and
  ``polish`` on its style.

D4 — System, Light and Dark
---------------------------

The stored setting accepts ``"system"``, ``"light"`` and ``"dark"``. A fresh
install defaults to ``"system"``; stored legacy values (``"nord"``,
``"modern_light"``) resolve to dark and light. System follows
``QStyleHints.colorScheme()`` and re-applies the theme on
``colorSchemeChanged``. Choosing Light or Dark also calls
``QStyleHints.setColorScheme`` so macOS title bars and native menus follow;
System resets it to ``Unknown``. A spike on macOS confirms
``colorSchemeChanged`` still fires after an explicit ``QApplication.setPalette``.
``apply_theme`` stays the single entry point and the settings combo gains
System. The three direct reads of ``theme/name`` become a call to the theme
module.

Spike result (2026-12-06). Measured on PySide6 with the real ``cocoa``
platform (not offscreen), system appearance Light, after ``setStyle("Fusion")``
and ``setPalette(QPalette(QColor("#14161b")))``. ``colorScheme()`` read
``Light`` at start and still ``Light`` after ``setPalette``. The Window role
read ``#14161b`` after ``setPalette`` and after every later
``setColorScheme`` call. ``setColorScheme(Light)`` while already Light emitted
nothing; ``setColorScheme(Dark)`` emitted ``colorSchemeChanged(Dark)``;
``setColorScheme(Unknown)`` emitted ``colorSchemeChanged(Light)`` (the system
value), so Unknown does resolve back to the OS scheme. Under
``QT_QPA_PLATFORM=offscreen``, ``colorScheme()`` stays ``Unknown`` even after
``setColorScheme(Dark)``, so tests cannot observe the real scheme. NOT
tested: flipping System Settings > Appearance while the app runs (changing the
user's system appearance was not authorized for this spike). The user must
check that on macOS. Until then the signal after an OS-level flip is
unverified, so the theme module always includes the defensive fallback: the
``colorSchemeChanged`` handler re-applies the ``QPalette`` (idempotent and
guarded against recursion), and an ``eventFilter`` on ``QApplication`` treats
``QEvent.Type.ThemeChange`` as a scheme change too.

D5 — Fonts and sizes
--------------------

DOE is registered in ``FONTS`` and is the Old English face everywhere the
brief says Gentium. Anvers is retired for Old English text; a plan task
audits its remaining uses (``sentence_card.py``, ``token_details_sidebar.py``)
and moves each to DOE or Inter, and Maranatha is audited the same way. Inter
is added as an asset with its OFL license file and a ``FONTS`` entry; DOE's own
redistribution license is confirmed and added too. The ``Semibold`` filename
case is fixed. Sizes use ``QFont.setPixelSize`` with the brief's pixel
values, so no per-platform point conversion is needed. Line height is
``QTextBlockFormat.setLineHeight(round(1.3 * px), FixedHeight)``; proportional
130% is not used (it is a percentage of the font's natural pitch and gives
~1.6 em with DOE). (Corrected by ADR 0027: DOE's natural pitch at 21 px
measures 26 px, not 27 px, so the card sets a fixed 27 px line for verse; see
:ref:`adr_0027_sentence_card`, Implementation notes.)

D6 — Widgets repaint on theme change
------------------------------------

An application-level ``Theme`` object (a ``QObject`` in ``theming.py``) holds
the current ``Palette`` and emits ``changed``. Widgets that draw with a
``Palette`` color the stylesheet cannot supply (verse card background, legend
swatches, the painted token layer of
:ref:`adr_0028_inline_highlighting`) subclass a small ``QWidget`` mixin that
connects to ``changed`` and repaints; ``HighlightLayers`` is not a widget and
asks its editor. ``MainWindow.refresh_theme_dependent_widgets``,
``ProjectWorkspace.refresh_theme_colors`` and ``SentenceCard.refresh_theme``
are deleted in favor of the signal; ``HelpCenterDialog.refresh_theme`` stays
because it restyles web content. ``FullTranslationWindow`` joins the signal,
fixing its missing refresh.

D7 — Highlight colors move onto ``Palette``
-------------------------------------------

``HighlightStyle`` carries a ``Palette`` key (category kind plus name) in
place of a mixin attribute name, resolved against the current theme at
``compose`` time. ``AnnotationLookupsMixin``'s color constants,
``IDIOM_HIGHLIGHT_COLOR``, ``ThemeMixin.reddish`` and
``ThemeMixin.is_dark_theme`` are removed. Highlight text keeps the default
text color: the old ``_foreground`` inversion (base color text on a bright
tint) is dropped because the brief's tints are translucent.

D8 — Unmocked dialogs inherit
-----------------------------

Every dialog the canvas does not show (Restore, Backups, Remembered
Annotations (one class, global and project), Annotation Preset Management,
Append Text, Settings, New, Edit, Delete and Import Project, Note, Log Viewer,
Help Center, the migration, unknown-revision and lock notices, the inline
project-notes dialog in the full translation window, and ``QMessageBox``)
gets the mocked dialogs' look from D3 alone: dialog background, flat inputs,
list and table rows with padding and no grid, primary, secondary and
danger-text buttons. They are not redesigned.

Consequences
============

- The app's look no longer depends on a third-party palette package, and the
  new roles and the ten highlight hues have a home.
- The card #124 "done when" is checkable by a grep for ``setStyleSheet``.
- The migration touches the 13 files with ``setStyleSheet`` calls, the three
  theme-reading sites, the highlight modules, the two ``ThemeMixin``
  consumers, ``application.py``, ``pyproject.toml``, the spec,
  ``test_theming.py`` and tests that assert on colors.
- Per-theme generated arrow and indicator images are a small asset pipeline
  the template depends on.
- Adding Inter and registering DOE enlarge the bundle and need license files.
- User-facing help must follow the UI: the topics under ``oeapp/help/topics/``
  (``full-translation-window``, ``annotation-guide``, ``idioms-guide``,
  ``notes-guide``, ``start-here``, ``remembered-annotations``) are updated and
  the generated macOS help bundle is rebuilt as the last task of each phase
  (AGENTS.md: clear in-app help is mandatory). The idioms guide loses any
  mention of the Idiom highlight mode.
- ``CONTEXT.md`` is updated with this series: Highlighting Mode no longer
  includes Idiom, and Stanza is a term. ADR 0027 keeps the "TODO" wording so
  the TODO Marker term still holds.

Alternatives considered
=======================

- **Keep ``qt_themes`` and layer overrides.** Rejected: its palettes cannot
  carry the new roles, and the overrides would be more inline style.
- **Theme entirely through QSS** (the brief's wording). Rejected: it
  contradicts Qt's guidance and card #124, and re-parsing a large sheet is the
  pattern the card is removing.
- **Gentium Book Plus for Old English.** Rejected by the translator; DOE is
  built for the language and is already in the repository.

Amendment (2026-12-08): Junicode replaces DOE
=============================================

DOE's GPL licence does not allow the app to bundle and redistribute it, so
the Old English face is now Junicode (SIL Open Font License 1.1, family
"Junicode", ``assets/Junicode-Regular.ttf``, licence in
``assets/licenses/Junicode-OFL.txt``). Junicode was checked against every Old
English character in the translator's corpus (ash, eth, thorn, wynn,
precomposed macron vowels, dotted c and g, combining marks) and covers all of
them. ``DOE.ttf`` and its licence file are removed. The decisions above are
kept as written for the record; wherever they say DOE, read Junicode. Measured at the fixed line pitches (23 px in 30 px prose, 21 px in 27 px verse) Junicode's diacritics are unclipped with no change to the pitches; its natural verse pitch is 27 px (DOE: 26 px), prose 29 px.

Related
=======

- Trello card #124 and the System, Light and Dark theme card.
- :ref:`adr_0004_highlight_layers`, :ref:`adr_0017_window_state_persistence`.
- :ref:`adr_0027_sentence_card`, :ref:`adr_0028_inline_highlighting`,
  :ref:`adr_0029_chrome_dock_dialogs`.
