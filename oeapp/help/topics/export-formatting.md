# Export Formatting

The application has two formatted document exports:

- **DOCX Export (File → Export → DOCX...)** for Word workflows.
- **PDF Export (Full Translation window)** for publication-style layout.

## PDF Export (Full Translation Window)

### Accessing Export

1. Open **View → Full Translation**
2. Click **Export PDF**
3. Choose a save location

A progress dialog stays open while the PDF compiles. **Cancel** stops the compile. The window waits until the compile finishes or you cancel it. The application does not freeze.

### PDF Structure

- Landscape page orientation
- Title: `Translation: <project title>`
- Source and translator metadata (if set)
- Two real side-by-side columns:

    - Left: Old English
    - Right: Modern English translation
    - A chapter heading is bold and in capitals, and starts a new page for both columns unless it is the first sentence of the text
    - A section heading is bold, in its own case
    - A subsection heading is italic, in its own case
    - An untranslated heading shows its Old English on the right as well

- Real footnotes in the Old English flow from sentence notes
- Optional **About this text** section from project notes
- **Glossary** section in two columns

### Footnotes

- Notes are anchored at the end word of each note span
- Footnote numbers are clickable in supporting PDF viewers

### Glossary

- One entry per unique `(normalized root, part-of-speech)`
- Display uses an original root form (with diacritics/dashes preserved), with alternate spellings shown as variants
- Senses are merged and deduplicated
- Attested forms are listed with compact DB-code annotations and optional italicized contextual senses in parentheses
- Verb classifier metadata may include:

    - `[impers]` (impersonal)
    - `[intrans]` (intransitive)
    - `(+ inf)` (requires infinitive)
    - `(+ dat)` (requires dative object)
    - etc.

## DOCX Export (File → Export → DOCX...)

The File menu export creates a Microsoft Word (.docx) document with annotated
sentence formatting. A heading sentence is the heading text only: no sentence
number and no annotation glosses. Chapter headings are bold and in capitals,
and start a new page unless the heading is the first sentence of the text.
Section headings are bold, in their own case. Subsection headings are italic,
in their own case. An untranslated heading repeats its Old English in the
translation.

## Accessing Export

1. Press **Ctrl+Shift+E** or go to **File → Export → DOCX...**
2. Choose a save location
3. The document is generated automatically

## Document Structure

### Title

- Project name appears as the document title

### For Each Sentence

#### Sentence Number

- Format: `[N]` where N is the sentence number
- Bold text

#### Old English Text

- Italic formatting
- Annotations appear directly on words:

    - **Superscripts**: POS abbreviations, case, number, gender codes
    - **Subscripts**: Detailed morphological information (declension, verb class, etc.)

#### Modern English Translation

- Regular text (not italic)
- Appears below the Old English text

#### Blank Line

- Separates sentences for readability

#### Notes (if any)

- Clarifying notes listed separately
- Not part of the grammatical annotations

## Annotation Format

### Superscripts

- **POS abbreviations**: `pron:rel`, `n:`, `v:`, `adj:`, etc.
- **Case codes**: `nom`, `acc`, `dat`, `gen`, `inst`
- **Number codes**: `sg`, `pl`
- **Gender codes**: `m`, `f`, `n`

### Subscripts

- **Declension details**: `dat1` (dative singular), `acc1` (accusative singular)
- **Verb class**: `w1`, `w2`, `s3`, etc.
- **Compact morphological tags**: Detailed information in abbreviated form

### Example Format

The word "hē" might appear as:

- Base: `hē` (italic)
- Superscript: `pron:m.sg.nom`
- Subscript: `pers`

## Handling Missing Data

- Missing annotations: Displayed as "—" or omitted

## Font Sizes

- Old English text: Normal size, italic
- Superscripts: 8pt
- Subscripts: 8pt
- Translation: Normal size
- Notes: Normal size

## Style Reference

The exported DOCX uses standard Word styles:

- **Title**: For project name
- **Body**: For sentence content
- **Default**: Base paragraph style

You can customize these styles in Word after export if needed.

## Tips

1. **Review before export**: Check your annotations are complete
2. **Use notes**: Add clarifying notes for complex constructions
3. **Consistent formatting**: The export maintains consistent formatting across all sentences

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
