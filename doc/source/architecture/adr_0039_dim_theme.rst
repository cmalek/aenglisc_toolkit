.. _adr_0039_dim_theme:

===========================================================
ADR 0039: Dim theme between Dark and Light
===========================================================

:Status: Accepted
:Date: 2026-12-17

Context
=======

The application has two concrete themes, Dark and Light, plus a ``system``
setting that picks one of them from the operating system
(``oeapp/ui/theming.py``). A third, warm grey-brown **Dim** theme, sitting between
the two in lightness, is wanted for the Scriptorium canvas (artboards in
section "A · Scriptorium Dim", including ``PrefsDim``). It is a colours-only
theme: same layouts, fonts and QSS template.

Facts that constrain the decision (checked in the code, not taken from the
brief):

- **A theme is one frozen ``Palette`` dataclass** (26 fields, including
  ``name``, ``tint_alpha`` and ``categories``), registered in
  ``PALETTES`` and rendered through the single template
  ``oeapp/themes/default.qss`` with ``string.Template`` tokens (``$window``,
  ``$chip`` ...). ``ThemeName`` and ``SettingValue`` are closed ``Literal``\ s,
  ``normalize_theme_setting`` maps any unknown stored value to ``system`` and
  ``migrate_theme_setting`` **rewrites** the stored key when the value is not
  already normalized.
- **Only the colours the QSS uses exist as fields.** Five roles in the Dim brief
  have no ``Palette`` field today: *selected card*, *raised segment*, *faint row
  divider*, *window border* and *brightest text (headings)*. A selected card is
  marked by the ``card_active_outline`` outline, not a fill. The app uses native
  window frames, so no window border is drawn. Every row separator uses
  ``divider``. The "raised segment" idea exists only as the checked Preferences
  segment, which uses ``chip``. Headings are drawn with ``text_primary`` by four
  rules: ``QLabel[role="heading"]``, ``QLabel#dock_title``,
  ``QDialog#remembered_dialog QLabel#remembered_heading`` and
  ``QDialog#edit_project_dialog QLabel#edit_heading``.
- **Dark's tint alpha is ``0x70``,** not the ``0x80`` in the brief. The Light
  alpha is ``0x4d`` as stated. Dim's ``0x6b`` still lies between the two.
- **``card_active_outline``** is a palette role the brief does not list.
- **Qt's colour scheme is set per setting** (``_SCHEMES``); ``system`` maps to
  ``Unknown`` and is resolved by ``Theme._effective``.
- **No production code outside ``theming.py`` branches on the palette name, and
  nothing outside it constructs a ``Palette``.** ``Palette.is_dark`` has no
  production caller; ``ThemeAssets`` only uses ``palette.name`` in SVG file
  names. Hard-coded light/dark lists do exist in ``settings.py`` (the segment
  list), ``qtscreenshotter/shotlist.py`` (``THEMES``, ``theme`` Literal),
  ``qtscreenshotter/bootstrap.py``, the tests that parametrise on
  ``["dark", "light"]`` (``tests/test_theming.py``, ``tests/test_log_row_delegate.py``,
  ``tests/conftest.py``) and the docstring in ``application.py``.
- **Rendered QSS and ``QPalette`` are not stable fixtures.** The stylesheet embeds
  absolute asset paths from a per-session temporary directory, and
  ``QPaletteBuilder`` derives chrome colours with ``lighter``/``darker`` and a
  Qt-version-dependent ``Accent`` role.
- **The checked Preferences segment matches two rules:** the ID rule
  ``QDialog#preferences_dialog QPushButton#segment_button:checked`` (``$chip``)
  and the generic ``QPushButton[variant="segment"]:checked`` (``$accent``). The
  ID rule wins on specificity.
- **Contrast of the brief's hexes was computed (WCAG 2.x, the project's
  ``contrast_ratio``):** primary, body, secondary and Modern English text are
  7.3 to 11.5 against Dim's window and card; *muted* is 5.24 and 4.82; *faint*
  is 3.91 and 3.60 (Dark's faint is 3.96 and 3.74). At the brief's ``0x6b``
  alpha, primary text over the genitive/``E`` yellow tint on the Dim card is
  3.91 and over the ``L`` lime tint 4.2; Dark's worst case is 4.6. The highest
  alpha that keeps every highlight at 4.5 or better on the Dim card is
  ``0x5b`` (worst case 4.52).

The requirement "Dark and Light look exactly as before" must be provable, not
assumed.

Decision
========

D1 — Dim is a third ``Palette`` rendered through the unchanged template
-----------------------------------------------------------------------

Add ``DIM_PALETTE`` (``name="dim"``) and register it in ``PALETTES``. ``ThemeName``
becomes ``"light" | "dim" | "dark"`` and ``SettingValue`` becomes
``"system" | "light" | "dim" | "dark"``. ``default.qss`` is not forked. The
themed SVG files (``combo-arrow-dim.svg`` and so on) are written by the existing
``ThemeAssets`` from the palette name.

D2 — Two new palette fields, ``raised_segment`` and ``text_heading``
---------------------------------------------------------------------

Add ``Palette.raised_segment`` and change **only** the ID rule
``QDialog#preferences_dialog QPushButton#segment_button:checked`` from ``$chip`` to
``$raised_segment``. The generic ``QPushButton[variant="segment"]`` rules are
not touched.
Its value in Dark and Light **equals their current ``chip``** (``#262b35`` and
``#ece7dd``), so both render byte-identically. Dim's value is ``#4a453e``.

Add ``Palette.text_heading`` (the brief's "brightest text") and change the four
heading rules named in the Context from ``$text_primary`` to ``$text_heading``.
Its value in Dark and Light **equals their current ``text_primary``**
(``#f0ece2`` and ``#24211c``), not the brief's Dark ``#f7f3e9``, so both render
byte-identically. Dim's value is ``#f4efe4``.

The other three roles (*selected card*, *faint row divider*, *window border*)
have no consumer and are **not added**: a field nothing reads cannot be
verified or seen. Their Dim hexes from the brief are recorded here for a future
change (``#383530``, ``#37342f``, ``#1f1d1a``).

D3 — Dim palette values
-----------------------

Mapped from the brief to existing field names. ``accent``, ``on_accent``,
``positive``, ``danger`` and all ten highlight category colours are copied from
Dark unchanged.

=====================  =========  ========================  =========
Field                  Dim        Field                     Dim
=====================  =========  ========================  =========
``window``             #2e2b27    ``text_primary``          #eee8dc
``title_bar``          #24221f    ``text_body``             #e6e0d4
``toolbar``            #292723    ``text_secondary``        #d4cdbf
``card``               #34312c    ``text_modern``           #c9c2b4
``dialog``             #2e2b27    ``muted``                 #a59d8f
``input``              #26241f    ``faint``                 #8e8679
``button``             #34312c    ``input_border``          #4a453d
``chip``               #3d3933    ``hover_border``          #6b6458
``divider``            #3d3934    ``row_hover``             #3a3631
``raised_segment``     #4a453e    ``text_heading``          #f4efe4
``tint_alpha``         ``0x5b``   ``card_active_outline``   #9a8b73
=====================  =========  ========================  =========

**Derived (not in the brief):** ``card_active_outline`` = ``#9a8b73``. Same warm
hue as Dark's ``#867863``, lifted so the outline keeps Dark's contrast (3.89 on
the Dim card and 4.24 on the window, against Dark's 3.97 and 4.21).

**Deviation from the brief:** ``tint_alpha`` is ``0x5b`` (about 36%), not
``0x6b``, because ``0x6b`` leaves highlighted text under 4.5:1 (D6).

D4 — Setting, persistence and ``System``
----------------------------------------

``"dim"`` is stored in ``theme/name`` next to ``"dark"``, ``"light"`` and
``"system"``. ``normalize_theme_setting`` accepts it; all existing stored values
and legacy names normalize exactly as before. ``Theme._effective`` gets an
explicit ``"dim"`` branch returning ``"dim"`` (without it ``"dim"`` would fall
through to dark), and ``_SCHEMES`` gets a ``"dim"`` entry (without it ``apply``
raises ``KeyError``). ``system`` still resolves only to ``"light"`` or ``"dark"``, never
Dim. ``_SCHEMES["dim"]`` is ``Qt.ColorScheme.Dark`` so native widgets and the Qt
palette base are dark. ``Palette.is_dark`` becomes true for Dark and Dim.

D5 — Preferences Theme row
--------------------------

The segmented control becomes ``Dark | Dim | Light | System`` in that order and
the help text becomes "Dim sits between Dark and Light. Applies to every
window." Live preview, cancel-revert and save-only-if-changed are unchanged.
The docstrings that list the setting values (``settings.py``, ``theming.py``,
``application.py``) are updated.

D6 — Readability is a tested property, with a stated scope
----------------------------------------------------------

A test asserts, for Dim, a contrast of at least 4.5:1 for ``text_primary``,
``text_body``, ``text_secondary``, ``text_modern`` and ``muted`` against
``window``, ``card``, ``dialog`` and ``input``, and for primary text over every
category tint composited on ``window`` and ``card`` as a **single layer**.
``faint`` is **excluded**: it colours disabled controls and empty-state text
only, and it is below 4.5 in Dark and Light too. Also tested: ``dim`` stays
``dim`` after an OS colour-scheme change, and cancelling Preferences from Dim
restores Dim.

Accepted gaps, measured and stated rather than hidden: primary text over a
category tint on ``row_hover`` (worst 4.28) and ``chip`` (4.16); **stacked**
highlight layers (the accent context layer under a category tint, worst 2.99 on
the card, genitive/``E``), which Dark also has; muted on ``chip`` (4.27),
``row_hover`` (4.46), ``divider`` (4.27) and ``raised_segment`` (3.53); faint on
``chip`` (3.19). No label or help text sits on those backgrounds today.

Known gap with an **open decision** (not accepted): ``SPAN_COLOR`` and
``SPAN_IDIOM_COLOR`` (``oeapp/ui/mixins.py``, the selected-token and idiom
highlights) are theme-independent constants. Primary text over them measures
3.80/3.70 on the Dim card, 3.98/3.88 on the window and 4.21/4.13 on the input
(Dark: card 4.66/4.59, window 4.85/4.85, input 4.47/4.40), below 4.5:1 on Dim.
It is tracked by the strict xfail in ``test_constant_and_accent_styles_meet_aa``.
Making the span alpha and colour palette-driven needs a follow-up decision.

D7 — "Dark and Light look exactly as before" is proved by a baseline
---------------------------------------------------------------------

Before any edit, the rendered application stylesheet of Dark and Light is
captured from ``master`` as a test fixture, with the per-run asset directory
replaced by a placeholder, and the ``QPalette`` is captured as a per-role hex
dump (not a Qt object comparison). After the change the test requires both to be
identical; the Qt version is pinned by the lockfile. The only rewired rule is the
one named in D2, and its value is unchanged in Dark and Light. Byte-identical
output proves the stylesheet and palette, not the pixels, so the existing
live-theme tests must still pass unchanged.

D8 — Documentation and screenshots
----------------------------------

Update the in-app help topic ``settings.md`` and regenerate both generated HTML
copies (``oeapp/help/assets/settings.html`` and the macOS help bundle), and the
changelog to say that a Dim theme exists, what it is, that its stored name is
``dim`` and that System never picks it.

**No Dim screenshots, and the screenshotter is not changed.** More themes are
planned, so a screenshot per theme would multiply; the docs only need to show
that there is more than one theme. The ``themes`` shot (Dark and Light) stays
as it is. The one doc image that is wrong after this change is the Preferences
shot (id ``settings``, ``scene = "settings_dialog"``): it shows a three-segment
Theme control, so it is **re-taken once after implementation** with the existing
Dark or Light theme, showing ``Dark | Dim | Light | System``.

Consequences
============

- Choosing Dim restyles every window and dialog because all of them already
  draw from the application stylesheet and palette; no window needs code.
- Three surfaces in the brief (selected card fill, window border, faint row
  divider) are **not** realised. If a later design
  needs them, each is a new field plus a QSS rule, added for all three themes.
- Dim's highlights are a little fainter than the brief asked for (D3).
- *Faint* text in Dim is under 4.5:1, which is the existing convention.
- *Muted* is under 4.5:1 on ``chip`` (4.27) and ``row_hover`` (4.46). No label
  or help text sits on those today; a future one would need review.
- **Downgrade loses the choice.** An older build reads ``"dim"`` as unknown,
  normalizes it to ``system`` and, through ``migrate_theme_setting``, rewrites
  the key. Not mitigated: it is a desktop app updated forward.
- The Qt style stays Fusion with a dark colour scheme; there is no new OS
  integration.
- Adds one field to ``Palette`` and to the two existing palette constructor
  calls; nothing else constructs a ``Palette``. Tests that parametrise on
  ``["dark", "light"]`` gain a Dim case.
- **Dim chrome is low-contrast by design.** ``chip`` ``#3d3933`` against
  ``divider`` ``#3d3934`` is 1.00 (Dark 1.05), so the borders of
  ``paragraph_separator`` vanish, and ``button`` equals ``card``, so secondary
  buttons on cards rely on their border alone. Accepted; revisit only if the
  canvas review finds it unreadable.
- **Open decision: span highlights on Dim.** ``SPAN_COLOR`` and
  ``SPAN_IDIOM_COLOR`` give primary text under 4.5:1 on Dim (D6); a strict
  xfail tracks it until they become palette-driven.

Alternatives considered
=======================

- **Add all five missing fields.** Rejected for three of them: unread fields,
  and Dark's and Light's values would have to be invented or would change what
  they render. Two (``raised_segment``, ``text_heading``) have real consumers and
  are added.
- **Add Dim to the screenshotter and take a Dim shot.** Rejected: more themes
  are planned and a shot per theme multiplies; Dim is documented in text.
- **Use the brief's Dark hexes as the new fields' Dark values.** Rejected: it
  changes Dark (the checked segment would go from ``#262b35`` to ``#2c323d``).
- **Compute Dim from Dark algorithmically.** Rejected: the brief supplies hand-
  tuned hexes, and a function would be harder to audit than a table.
- **Fork the QSS for Dim.** Rejected: the brief says same template, and two
  templates drift.
- **Let ``system`` choose Dim.** Rejected by the brief.
- **Keep ``0x6b`` and exempt highlighted text from the contrast rule.**
  Rejected: highlighted tokens are the text the translator reads most.

Related
=======

- ADR 0026 to 0030, 0033: the Scriptorium redesign, theming and the Preferences
  dialog this extends.
- Canvas: ``https://claude.ai/artifact/RDpPGeac4fhkU5yTgy8zmE`` (Scriptorium Dim,
  ``PrefsDim``).
