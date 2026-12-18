# Ænglisc Toolkit

Domain language for a local-first desktop tool that helps a human translator
organize Old English text, morphological annotation, notes, and Modern English
translation. The translator makes every linguistic decision; the app does not
auto-translate or auto-annotate.

## Language

### Core work

**Translator**:
The human reader who creates projects, chooses translations, and assigns
annotations. The app never acts as the translator.
_Avoid_: User (when you mean the linguistic role), annotator-as-bot, AI

**Project**:
A named body of work: one Old English source text plus the translator's
structure, annotations, notes, and Modern English translation.
_Avoid_: Document, file, corpus, workspace

**Undo History**:
The reversible actions available while one project is open. It starts fresh
when a different project is opened, when the open project is closed or
deleted, or when Old English text is appended to it. Opening the project
that is already open does not. Moving within the project does not. It is
not saved with the project.
_Avoid_: Backup, command stack, session log

**Source**:
The bibliographic origin of the Old English text in a project (edition,
manuscript, anthology, etc.).
_Avoid_: Origin (unscoped), provenance (unless you mean cataloguing metadata)

**Project Notes**:
Free-form project-level metadata about the work or text as a whole — not a
Note attached to tokens or a sentence.
_Avoid_: Notes (unscoped — see Note), description, comments

### Text hierarchy

**Chapter**:
A top-level division of a project's text, ordered within the project. When it
has a Chapter Heading, its title is that sentence's Old English Text. Clearing
that heading sets the title to the generated name `Chapter N`, which is not
an official title.
_Avoid_: Book, part (unless you truly mean a larger unit above chapter)

**Section**:
A division within a chapter, ordered within that chapter. When it has a
Section Heading, its title is that sentence's Old English Text. Clearing that
heading sets the title to the generated name `Section N`, which is not an
official title.
_Avoid_: Subsection (a Subsection Heading is not a further division), heading

**Paragraph**:
A prose block within a section that groups one or more sentences.
_Avoid_: Block, stanza (use Verse when poetry is meant)

**Sentence**:
The primary unit of parallel Old English and Modern English text: ordered OE
wording, optional Modern English translation, and ownership of its tokens,
idioms, and notes.
_Avoid_: Line (unscoped), unit, card (UI only)

**Selected Sentence**:
The one Sentence the translator is working on, shown with its full set of
actions. At most one Sentence is selected at a time. Clicking a Sentence or
selecting one of its Tokens selects it; choosing another Sentence or pressing
Esc deselects it. A Sentence whose Old English is being edited stays selected
until the edit is saved or cancelled.
_Avoid_: Focused card, active card, current sentence

**Structure Pill**:
The label on a Sentence that names its place in the text: its Heading role if
it has one, otherwise Chapter start, Section start or Paragraph start. It
opens the Mark as menu.
_Avoid_: Status, badge, tag, role button

**Heading Sentence**:
A Sentence the translator has designated as a Chapter Heading, a Section
Heading, or a Subsection Heading. It is still a Sentence.
_Avoid_: Title, rubric, caption

**Chapter Heading**:
The one Heading Sentence that opens a chapter: the first sentence of that
chapter's first section. In a verse project, a later chapter offers this only
after every earlier chapter already has one.
_Avoid_: Chapter title, section heading

**Section Heading**:
The one Heading Sentence that opens a section. It is the first sentence of
the section, except in the section that opens a chapter, where it may be the
second sentence, and only while the first sentence is the Chapter Heading.
A verse project, one in which every sentence is verse, has no Section
Heading. A text that mixes prose and verse is a prose project, so its prose
sections may have one.
_Avoid_: Section title, chapter heading, subsection heading

**Subsection Heading**:
A Heading Sentence that names a part inside a section and is not that
section's Section Heading. A section may have several. It is not the first
sentence of a section, and in the section that opens a chapter it is not the
second sentence either.
_Avoid_: Section, subsection (as its own division)

**Verse Section**:
A section whose sentences are verse. It may have Subsection Headings. Its
name in the section menu is the line range `Lines N-M`. A Chapter Heading
does not replace that name. A verse project is one in which every sentence
is verse. A chapter heading at the start of a section does not count as
prose. A text that mixes prose and verse, such as Cædmon's Hymn, is a prose
project.
_Avoid_: Section N, section heading

**Stanza**:
The Sentence that covers one group of Verse Lines in a Verse Section. It is
still a Sentence, with its own Old English Text, Modern English translation,
tokens and notes.
_Avoid_: Verse paragraph, block

**Verse Line**:
A poetic line number (or inclusive range) associated with a sentence when the
source is verse rather than continuous prose.
_Avoid_: Line number (unscoped), stanza line (unless you mean a stanza block)

### Words and spans

**Token**:
A single Old English word occurrence in a sentence, in reading order, with an
exact surface spelling.
_Avoid_: Word (when you mean the domain object), form, item

**Surface**:
The exact Old English spelling of a token as it appears in the text, including
case and diacritics.
_Avoid_: Text, spelling (unscoped), form (unscoped), lemma

**Root**:
The dictionary headword or root form the translator assigns on an annotation
(e.g. `sumor` for an attested surface). Canonical term for dictionary form;
do not say lemma.
_Avoid_: Lemma, stem (unless discussing morphology theory), base form

**Normalized Form**:
A derived comparison key for a surface or root used for grouping and search:
lowercased, diacritics stripped, hyphens removed, `ð` folded to `þ`, with OE
letters such as `æ` and `þ` kept.
_Avoid_: Normalized surface (when you mean the general rule), slug, key,
partially normalized spelling

**Partially Normalized Spelling**:
A Normalized Form that keeps length marks. Lowercased, hyphens removed, eth
folded to thorn, and diacritics other than macrons removed, including the dots
on `ċ` and `ġ`. `gē` and `ge` differ; `Hē` and `hē` do not, nor do `ðæt` and
`þæt`, nor `ġe-wāt` and `gewāt`.
_Avoid_: Normalized form, normalized spelling, slug

**Idiom**:
A contiguous multi-token span the translator treats as one annotation unit
because meaning or grammatical role belongs to the phrase as a whole — not
limited to fixed idiomatic expressions.
_Avoid_: Phrase, MWE, multiword expression, collocation (unless speaking
linguistics outside this app)

**Span**:
A contiguous token range inside a sentence used as the target of a note or
idiom.
_Avoid_: Range (UI gesture only), selection (UI only)

### Annotation

**Annotation**:
The translator's morphological and grammatical analysis of exactly one token
or one idiom, including POS, features, and lexical metadata.
_Avoid_: Tag (alone), label, parse, analysis (unscoped)

**Part of Speech (POS)**:
The primary word-class (or phrase-class, for an idiom) chosen for an
annotation: noun, verb, adjective, pronoun, determiner/article, adverb,
conjunction, preposition, or interjection.
_Avoid_: Category, word class (unless teaching linguistics), tagset entry

**Meaning**:
The Modern English gloss of the root or word in general (dictionary-style),
shown as ModE in the token table.
_Avoid_: Translation (that's sentence-level Modern English), definition
(prefer this term only in UI copy that already says "definition of root"),
sense

**Sense**:
The contextual meaning of this attested use in this place — distinct from the
general Meaning of the root.
_Avoid_: Meaning (unscoped), gloss (unscoped), instance meaning

**Confidence**:
The translator's certainty that an annotation is correct, expressed as a
percentage from 0 to 100.
_Avoid_: Score, probability, quality

**TODO Marker**:
A flag on an annotation that it still needs review or completion.
_Avoid_: Incomplete flag, review flag, FIXME

**Incremental Annotation**:
The practice of filling annotation fields over time — starting with POS and
refining features later — rather than requiring a complete analysis at once.
_Avoid_: Partial save (mechanism), draft mode

**Annotation Preset**:
A named, reusable bundle of annotation field values for a given POS, applied
manually when filling the annotation form.
_Avoid_: Template (unscoped), remembered annotation, default

**Copied Annotation**:
The field values of one token's annotation, held by the app for the current
session so they can be pasted onto another token. Excludes timestamps.
Independent of the system clipboard.
_Avoid_: Clipboard annotation (conflates with the system clipboard), remembered
annotation, preset

**POS Field Catalog**:
The single definition, per part of speech, of which annotation fields exist,
their canonical labels, and their order. The annotation form, the preset form,
and the token details view all present the same catalog.
_Avoid_: Field list, form schema, field specs (per-surface copies)

**Remembered Annotation**:
A token-only annotation template for one Partially Normalized Spelling, scoped
globally or to one project and batch-applied to every token with that
spelling. A scope holds only one entry for that spelling, so `hē` and `Hē`
are the same entry, as are `ðæt` and `þæt`, and `ġe-wāt` and `gewāt`. `gē`
and `ge` are different entries. Remembering a spelling that matches the one
existing entry updates that entry. Remembering does not choose when that
spelling is already an Ambiguous Remembered Annotation. An entry that is
part of an Ambiguous Remembered Annotation is not applied.
_Avoid_: Annotation preset, cached annotation, autocomplete, memory, normalized
form

**Annotation Propagation**:
Copying one token's annotation onto the other tokens in the project that
share its Partially Normalized Spelling. It does not consult a Remembered
Annotation.
_Avoid_: Apply remembered annotations, meaning propagation

**Meaning Propagation**:
Giving one annotation's Meaning to every other annotation in the project
whose Root has the same Partially Normalized Spelling.
_Avoid_: Annotation propagation, remembered annotation, normalized form

**Ambiguous Remembered Annotation**:
Two remembered annotations in one scope whose Partially Normalized Spellings
are identical, whether or not the rest of the annotation agrees. Neither is
applied: choosing between them would mean translating. A project entry and a
global entry for the same Partially Normalized Spelling are not ambiguous; the
project entry wins.
_Avoid_: Conflict, duplicate, case variant, normalized form

**Global Scope**:
Availability of a remembered annotation across all projects.
_Avoid_: System-wide, app-wide (unless talking about settings)

**Project Scope**:
Availability of a remembered annotation only inside one project; wins over a
global entry for the same Partially Normalized Spelling.
_Avoid_: Local scope (ambiguous), private

**Requires Infinitive**:
A verb annotation flag marking that the verb governs an infinitive complement
(e.g. modal and preterite-present verbs).
_Avoid_: Modal flag, auxiliary flag

**Impersonal**:
A verb annotation flag marking that the verb is used with no overt
grammatical subject performing the action.
_Avoid_: Subjectless flag, no-subject flag

**Transitivity**:
A verb annotation field recording whether the verb is transitive or
intransitive in this attested use.
_Avoid_: Valency (unless discussing linguistic theory generally)

### Notes and translation

**Note**:
Explanatory commentary attached to a token, a span of tokens, or a whole
sentence, numbered by position within that sentence.
_Avoid_: Project Notes, annotation, comment, footnote (export presentation
only)

**Old English Text**:
The source-language wording of a sentence (or the concatenated project text).
_Avoid_: OE string, original, source text (prefer Source for bibliography)

**Modern English Translation**:
The translator's target-language rendering of a sentence (or the concatenated
project translation).
_Avoid_: Meaning (token/annotation level), gloss, ModE (UI abbreviation only)

**Typed Run**:
The Modern English changes on one sentence while the translator is still
working there. One Undo reverts the whole run and leaves them on that
sentence, returning to it when it is not on screen. Redo restores it in
place. A click on that sentence's Old English text, a token on it, its
highlighting, Show Token Table, a single click on one of its notes, or a
menu with no choice keeps the run open. Edit OE, Add Note, a double-click
on a note, opening the annotation modal, a chapter or section choice, or
an Add Sentence or Mark as action ends it, as does leaving the sentence.
Coming back starts a new run. An Old English edit and a note become one
Undo Step on save, and are not a Typed Run.
_Avoid_: keystroke, edit session, merge

### Reading and export concepts

**Glossary**:
The reading inventory of one project's annotations in the exported Full
Translation: one entry per Root under its Normalized Form and part of speech,
and for a preposition also per case it governs.
_Avoid_: Dictionary, lexicon, vocabulary list, live glossary, Meaning Conflict

**Meaning Conflict**:
Two or more annotations of the same Root, part of speech, and (for nouns)
gender whose Meaning text differs. The whole Meaning field is compared, so
"war" and "war; battle" conflict. Inflectional differences (case, number,
person, tense) are never a Meaning Conflict, and same-spelling words of
different part of speech or gender are different entries, not conflicts.
_Avoid_: Inconsistency (unscoped), duplicate, mismatch

**Full Translation**:
The side-by-side reading of an entire project's Old English text and Modern
English translation, with notes and annotation details available in context.
_Avoid_: Parallel text view (mechanism), reader mode (generic)

**Old English Text Export**:
A plain-text reading copy of a project's Old English Text for sharing outside
the app: official titles, verse indent, a verse number every five lines,
without notes, annotations, or auto-generated titles.
_Avoid_: Combined, source dump, OE column dump

**Translation Export**:
A plain-text reading copy of a project's Modern English Translation for
sharing outside the app, with the same title and verse-number conventions as
Old English Text Export, without notes, annotation markup, or empty-sentence
placeholders.
_Avoid_: Combined, ModE dump, meaning export

### Highlighting

**Highlighting Mode**:
The single choice, made from the Highlight control on the selected sentence
card, of what to colour across the whole sentence: nothing, part of speech,
case, or number. Exactly one is active at a time. The translator may switch
individual categories on or off within the active mode.
_Avoid_: Highlighter type, filter

**Token Decoration**:
A mark painted over a Token's native tint: the coloured underline, the dashed
outline for Low Confidence, or the amber ring on the selected word. It is
drawn on top of the text and never fills, so a search fill stays visible.
_Avoid_: Overlay, badge

**Low Confidence**:
An annotation whose confidence is below 50. An unset confidence is not low.
It is drawn as a dashed outline and dashed underline in the category colour.
_Avoid_: Uncertain, weak annotation

**Legend**:
The row of category chips under the Old English text of the selected sentence
card while a Highlighting Mode is on. A chip hides or shows its category;
**All** and **None** set every chip at once. It collapses when the card is
deselected, while the tint and underline stay.
_Avoid_: Key, filter bar

**Highlight Layer**:
One independent kind of colouring shown over a sentence's Old English Text.
Each layer is set and cleared on its own and never disturbs the others.
_Avoid_: Highlight channel, selection group

**Mode Layer**:
The Highlight Layer that shows the sentence's current Highlighting Mode,
colouring every Token that mode cares about.
_Avoid_: Whole-sentence highlight, combo highlight

**Span Layer**:
The Highlight Layer marking the single Token or Span the translator has
selected.
_Avoid_: Selection highlight, single-instance highlight

**Search Layer**:
The Highlight Layer marking matches for the current search. It always shows
above the other layers, because a search match is the most important signal.
Every match is marked in yellow, except the Current Match.
_Avoid_: Find highlight, match highlight

**Section Navigator**:
The single record of which Chapter and Section the translator is in, with the
steps between them. Stepping to the previous or next Section crosses a Chapter
boundary and skips empty Chapters, so one Go command always moves through the
whole text. The toolbar's breadcrumb, the Go menu and the keyboard shortcuts
all read and change it.
_Avoid_: Chapter combo, section combo, navigation dropdown

**Search Scope**:
The part of the project a search looks in: OE Text, ModE text, Notes, or
All. It is chosen from the chip beside the search field, and the match
counter counts results within it.
_Avoid_: Search filter, search mode, scope dropdown

**Current Match**:
The one match the translator is on, the one `n` and `Shift-n` step from and
the one the match counter names. It is marked in orange with an underline, in
both light and dark themes, so it stands apart from the other matches. A
Modern English result that covers several occurrences in one sentence marks
only the first occurrence as the Current Match. A note result stands for one
note, and marks the first occurrence in that note. "Focus" in the app's
search methods means keyboard focus, not this mark.
_Avoid_: Active match, selected match, focused match, match focus

### Appearance

**Palette**:
The named colour roles the whole application draws from, such as the page
background, text, accents and the colours that mark parts of speech. There is
one dark, one dim and one light Palette; every colour on screen comes from the
Palette in use, so the themes stay consistent.
_Avoid_: Colour scheme, skin, colour theme

**Theme**:
The translator's choice of appearance: Dark, Dim, Light or System. System
follows the computer's own light or dark appearance and changes with it (it
never picks Dim); Dark, Dim and Light are fixed. Dim sits between Dark and
Light in lightness. Choosing a Theme takes effect at once, with no restart, and
the Theme announces the change so that everything on screen redraws in the
matching Palette.
_Avoid_: Mode, skin, dark mode (for the whole setting)

### Backup and transfer

**Backup**:
A timestamped, automatic or on-demand copy of the project database kept for
recovery. Distinct from a Project Export: a Backup covers every project in
the database, is not meant for sharing, and is restored rather than
imported.
_Avoid_: Snapshot, save point, project export (see Project Export)

**Pre-migration Backup**:
The Backup taken immediately before a Pending Migration runs, so a failed
migration can be rolled back. It is an ordinary Backup made by the same
service: it appears in the Restore dialog and counts toward retention. It is
never taken for a Fresh Database.
_Avoid_: `.pre-migration` file, migration snapshot, rollback copy

**Pending Migration**:
The state where the database's Alembic revision differs from the Alembic head
the code expects. This comparison is the only test for whether to migrate; the
application-version catalog (`migration_versions.json`) plays no part in it.
_Avoid_: Needs upgrade, version mismatch

**Unknown Database Revision**:
A database whose Alembic revision is not among the revisions the running code
knows, usually because a newer build migrated it or a Backup from a newer build
was restored. Startup stops with a dialog naming the application version to
install, or saying it cannot be determined; the Restore dialog refuses such a
Backup.
_Avoid_: Newer database, version mismatch

**Fresh Database**:
A database with no `alembic_version` table. It is built from the current
models and stamped at head rather than replaying revisions, because the
revision chain cannot be replayed from an empty database. Every released
database has `alembic_version`, so unversioned databases are out of scope.
_Avoid_: New DB, empty DB

**Project Export**:
A JSON (optionally gzip-compressed) serialization of one project's complete
data — sentences, tokens, annotations, and notes — used for sharing a single
project between Toolkit installations, or archiving that project. Distinct
from a reading-text export (Old English Text Export, Translation Export).
_Avoid_: Backup (see Backup), dump, save file, Combined

**Project Import**:
Loading a Project Export file into the application, creating a new project
from it.
_Avoid_: Restore (reserved for restoring from a Backup), load

### Diagnostics

**Application Log**:
The running record of what the app did, kept in a rotating file on the
translator's machine and read in the Application Logs window. It describes the
app's behaviour, never the translator's linguistic work.
_Avoid_: Session log (see Undo History), audit trail, history

**Log Entry**:
One record in the Application Log: when it happened, its level, the Logger that
wrote it, an Event Name and any Log Fields. An entry from older or non-structured
sources may lack the level, Logger and time.
_Avoid_: Log line (that is its Export text), message (that is the Event Name plus
its Log Fields)

**Event Name**:
The short phrase that says what happened in a Log Entry, for example
`project.saved` or `Application starting`.
_Avoid_: Message (unscoped), title

**Log Field**:
One named value attached to a Log Entry, such as `project_id=21`. A value may
contain spaces.
_Avoid_: Parameter, extra, key=value pair (that is how a field is displayed)

### Documentation screenshots

**Shot**:
One documentation screenshot: a named image file at a fixed size and location,
captured from the running app in a defined state. The Shot List is the single
record of which Shots exist and how each is taken.
_Avoid_: Screenshot (unscoped — it may mean any capture), image, figure

**Shot List**:
The versioned file that declares every Shot: its filename, destination, pixel
size, the project and position it shows, and the documentation pages that use it.
_Avoid_: Shotlist markdown, checklist, manifest

**Snapshot**:
A consistent copy of the live database taken at the start of a capture run.
The run works only on the Snapshot, never on the live database, and discards it
afterwards. Not a Backup: it is not kept or restorable.
_Avoid_: Backup, clone, test database
