# Documentation screenshots to take

Every file named here is in `doc/source/_static/`. A gray `PLACEHOLDER` image
stands in for each new shot until it is taken. Each shot also has an entry in
`doc/screenshots.toml`; sizes of the new entries are provisional
(`needs_review = true`). Each page marks a pending image with a
`.. TODO: screenshot <id>` comment above its `thumbnail`.

## New shots

| File | Page(s) | Size (pt) | Project and setup | What to capture |
| --- | --- | --- | --- | --- |
| `screenshot-main-toolbar.png` | project_organization, quickstart | 1337x60 | Judith; the scene splits it into 3 chapters in the Snapshot (second-chapter helper) | Top of the main window: breadcrumb `Project / Chapter ▾ / Section ▾` with the section arrows, the search field with scope chip and match counter, and the Full translation button. Project with 2+ chapters. Replaces chapter-section-toolbar. |
| `screenshot-breadcrumb-one-chapter.png` | project_organization | 1337x60 | any single-chapter project; no setup needed | The same toolbar in a one-chapter project: the Chapter segment is hidden and the breadcrumb reads `Project / Section ▾`. |
| `screenshot-breadcrumb-section-menu.png` | project_organization, headings | 1337x136 | a verse project (Judith, The Seafarer or The Battle of Maldon); popup scene; replaces screenshot-verse-section-menu | The Section drop-down in the breadcrumb open on a verse project, listing `Lines N-M` entries. |
| `screenshot-go-menu.png` | project_organization | 200x98 | Judith, split into 3 chapters in the Snapshot, on the second chapter; popup scene; shortcuts shown | The Go menu open: Previous/Next Section and Previous/Next Chapter with their shortcuts. |
| `screenshot-file-menu.png` | quickstart, projects | 344x220 | Judith; popup scene; Export submenu opened | The File menu open with the Export submenu expanded: Project file..., Old English..., Translation..., DOCX... (Ctrl+Shift+E). |
| `screenshot-edit-menu.png` | updating, annotation | 248x372 | Judith, second sentence selected; popup scene | The Edit menu open: Edit Project..., Append OE text... and the sentence actions that used to live in the Sentence menu, with shortcuts. |
| `screenshot-view-menu.png` | annotation, faq | 209x124 | Judith; popup scene | The View menu open: Word Details (Ctrl+Shift+D), Full Translation (Ctrl+Shift+F), View Logs, Reset Layout. |
| `screenshot-open-project-dialog.png` | projects, installation | 620x592 | modal dialog scene | The restyled Open project dialog with several projects listed, the search box, the sort menu, the "+ New project" button and Open. |
| `screenshot-edit-project-dialog.png` | projects | 640x672 | modal dialog scene | The Edit Project dialog with the Source help line and Cancel/Save. |
| `screenshot-mark-as-pill-states.png` | headings, project_organization | 947x300 | a project with a chapter heading; composite of three card headers; make it a composite once scenes exist | Three sentence-card headers stacked: the pill reading "Mark as", "Section start" and "Chapter heading". |
| `screenshot-annotate-dialog.png` | quickstart, annotation | 560x792 | modal dialog scene | The single-form Annotate dialog on a noun: word at the top, Grammar section with the POS combo and the Apply preset ▾ button visible. |
| `screenshot-annotate-dialog-review.png` | annotation | 560x792 | modal dialog scene; small-screen size | The Annotate dialog in a 1280x720 window, scrolled to Meaning and Review: Confidence slider at 60%, TODO ticked, pinned footer visible. |
| `screenshot-annotate-dialog-idiom.png` | annotation | 560x792 | modal dialog scene | The Annotate dialog for an idiom: the "Idiom:" header with the underlined, clickable word buttons. |
| `screenshot-details-dock-actions.png` | annotation | 357x918 | popup scene; main window 1728x1000 so the menu stays on screen | The Word details dock with a token selected, showing Edit annotation... and the ⋯ menu open with Remember globally, Remember for project, Propagate annotation and Force propagate meaning. |
| `screenshot-propagate-result-dialog.png` | annotation | 345x178 | modal dialog scene | The information dialog "N words updated to match ..." after Propagate annotation. |
| `screenshot-apply-preset-menu.png` | presets | 584x816 | popup scene; replaces annotation-preset-dropdown | The Annotate dialog with Noun chosen and the Apply preset ▾ menu open: two presets, a separator, Manage presets... last. |
| `screenshot-presets-manage-edit.png` | presets | 600x788 | modal dialog scene | The POS Presets window on the Verb tab with a preset selected and Edit clicked, so the detail form shows its values. |
| `screenshot-remember-mode-dialog.png` | remembered_annotations | 560x792 | modal dialog scene | The dialog "Remember Annotation: wæs" with Confidence, TODO and Sense shown and the preset controls disabled. |
| `screenshot-remembered-project-window.png` | remembered_annotations | 920x632 | modal dialog scene | Project Remembered Annotations with a part-of-speech filter applied, or the "No entries match the filter." state. |
| `screenshot-apply-remembered-result.png` | remembered_annotations | 420x335 | modal dialog scene | The "Apply Remembered Annotations" summary dialog showing the updated and skipped counts. |
| `screenshot-full-translation-verse.png` | translation | 1200x832 | a verse project; window scene | The Full Translation window on a verse chapter: verse line numbers in the gutter and the caesura gap. |
| `screenshot-full-translation-modes.png` | translation | 1291x300 | composite of three crops; make it a composite once scenes exist | Three crops of the toolbar switch: Old English, Side by side, Modern English, each with the active segment visible. |
| `screenshot-full-translation-search.png` | translation | 1200x832 | window scene with typed text | Full Translation with "cyn" typed in search, the counter at "2 / 17", the Current Match orange and underlined and the others yellow. |
| `screenshot-full-translation-notes.png` | translation | 1200x832 | window scene | Full Translation with the Notes section expanded, pills visible and one note selected; the Notes button with its badge. |
| `screenshot-full-translation-details-dock.png` | translation | 1291x700 | composite of two crops; make it a composite once scenes exist | Two crops: the Word details dock open on the right with a word selected, and the dock detached. |
| `screenshot-project-info.png` | translation | 460x422 | modal dialog scene | The Project info dialog opened from the Full Translation window. |
| `screenshot-export-pdf-button.png` | translation | 1200x56 | window scene | The Full Translation toolbar with Export PDF highlighted. |
| `screenshot-backups-dialog.png` | backups | 800x632 | modal dialog scene | Tools -> Backups... showing the five-column table of backups. |
| `screenshot-restore-dialog.png` | backups | 700x532 | modal dialog scene | Tools -> Restore... with one row selected and OK/Cancel visible. |
| `screenshot-log-viewer.png` | faq | 920x652 | window scene | The View Logs window. |

Shots that need two or more chapters (`main-toolbar`, `go-menu`) are taken in
Judith. Their scenes use `split_into_chapters` (`qtscreenshotter/scenes/_structure.py`),
which splits chapters in the Snapshot until there are three and undoes the
splits afterwards, so later Shots in the same run are not affected. The live database
is never touched. A verse project's breadcrumb reads `Lines N-M` where a prose
project's reads `Section N`; the page text covers both.

## Existing shots to retake

Taken from the docs audit. The UI refresh changed the toolbar, the menu bar,
the sentence-card header and the dialogs.

| File | Page | Verdict |
| --- | --- | --- |
| `screenshot-themes.png` | index | Retake. Composite of the new light and dark main window. |
| `screenshot-dark.png` | (themes input) | Retake. Still the old UI. `screenshot-light.png` is current. |
| `screenshot-mark-as-menu.png` | project_organization | Retaken, 947x219 (`mark_as_menu` on the first sentence of Edmund's second paragraph, so the menu lists Section Start; Chapter Start shows only where a split is allowed). Was: the card header now has a structure pill, not a Mark as button. Also retake if the open menu lists a heading. **Chapter Start** is the split that begins a new chapter, separate from **Chapter heading**. |
| `screenshot-chapter-section-toolbar.png` | project_organization | Replaced by `main-toolbar` and `breadcrumb-one-chapter`. |
| `screenshot-help-center.png` | project_organization | 1200x832
| `screenshot-new-project-dialog.png` | projects | 600x776
| `screenshot-annotation-modal.png` | annotation | Replaced by `annotate-dialog`. The old layout had boxed sections. The dialog is now one scrolling form. |
| `screenshot-idiom-selection.png` | annotation | Retaken, 947x320 (`idiom_selection_card`). |
| `screenshot-annotation-sidebar.png` | annotation | Retaken, 1337x1006 (`token_selected_window`), with the Edit annotation button visible. |
| `screenshot-propagate-context-menu.png` | annotation | Retaken (`token_context_menu`), cropped to the menu. |
| `screenshot-annotation-preset-dropdown.png` | presets | Replaced by `apply-preset-menu`. |
| `screenshot-save-as-preset-button.png` | presets | Retake. The button is now **Save as preset** in the dialog footer. |
| `screenshot-remember-context-menu.png` | remembered_annotations | Retaken (`token_context_menu`), cropped to the menu. |
| `screenshot-apply-remembered-menu.png` | remembered_annotations | Retaken, 263x172 (`apply_remembered_menu`), a free-standing Tools menu. |
| `screenshot-full-translation.png` | translation | Retaken, 1200x832 (`full_translation_window`), Side by side with the new gutter. |
| `screenshot-notes.png` | translation | Retaken, 947x320 (`sentence_card`). |
| `screenshot-pdf-glossary.png` | translation | Not checked against the app. Look at it when retaking the others. |

Still accurate: `screenshot-light.png`, `screenshot-settings.png`,
`screenshot-pos-presets-dialog.png`, `screenshot-remembered-annotations-dialog.png`,
`screenshot-heading-pdf.png`.

## Heading shots

Take these after heading sentences are implemented. The Headings page references
each filename. All of them also need the new card header, so the retakes in the
table below are not optional.

| File | What to capture |
| --- | --- |
| `screenshot-heading-chapter-menu.png` | **Mark as ...** open on the first sentence of the first chapter, in a prose project or in a verse project's first chapter. The menu shows **Chapter heading**. The Old English on the card is in its real case, not capitals. Do not use a later chapter of a verse project for this shot. |
| `screenshot-heading-section-menu.png` | A prose project. **Mark as ...** open on the second sentence of that chapter's first section, while the first sentence is a chapter heading. The menu shows **Section heading**. A verse project never shows this item. |
| `screenshot-heading-subsection-menu.png` | **Mark as ...** open on a later sentence in the section. The menu shows **Subsection heading**. A verse section can supply this shot. |
| `screenshot-verse-section-menu.png` | The **section dropdown** in the toolbar, not **Mark as ...**. Open it on a verse section in Judith, The Seafarer, or The Battle of Maldon. The list shows a name such as `Lines 101-200`. |
| `screenshot-verse-no-section-heading.png` | **Mark as ...** on the first sentence of a later verse section, such as Verse 101-105. The menu lists **Not Paragraph Start**, **Not Section Start**, and **Chapter Start**. It does not list **Section heading**. |
| `screenshot-heading-cleared-dialog.png` | The dialog after **Not a heading** on a chapter heading whose next sentence was a section heading. The message should name that sentence and `Section N`. Take this in a prose project. |
| `screenshot-heading-refused.png` | The warning when a move would leave a heading in the wrong slot, for example **Add Sentence → Before** on a chapter heading. |
| `screenshot-heading-full-translation.png` | The Full Translation window with a chapter heading in capitals and bold, a section heading in bold, a subsection heading in italics, and one heading that has no Modern English so the right column shows the Old English. The section heading has to come from a prose project. |
| `screenshot-heading-pdf.png` | A PDF page that opens with a later chapter's heading in capitals, Old English on the left and Modern English on the right. Not the first page of the text. In a verse project, name the earlier chapters before this later chapter heading will exist. |

Also retake `screenshot-mark-as-menu.png` if that open menu now lists a heading. The Project Organization page uses it for **Paragraph Start**, **Section Start**, and **Chapter Start**. **Chapter Start** is the split that begins a new chapter. It is separate from **Chapter heading**, which names a chapter that already exists.
