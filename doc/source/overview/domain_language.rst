===============
Domain Language
===============

``Ænglisc Toolkit`` uses a handful of terms consistently, in the
application, in error messages, and in the in-app help documentation.

The application, in one sentence
=================================

``Ænglisc Toolkit`` is a local-first desktop tool that helps a translator
organize Old English text, morphological annotation, notes, and Modern
English translation — the translator makes every linguistic decision; the
app never auto-translates or auto-annotates.

Glossary
========

Your work
---------

**Project**
   A named body of work: one Old English source text plus its structure,
   annotations, notes, and Modern English translation.

**Source**
   The bibliographic origin of a project's Old English text (edition,
   manuscript, anthology, etc.).

**Chapter / Section / Paragraph / Sentence**
   The text hierarchy, in order from largest to smallest. A **Sentence**
   is the primary unit you work with — it pairs Old English wording with an
   optional Modern English translation, and owns its tokens, idioms, and
   notes.

**Heading sentence**
   A sentence you have marked as the chapter heading, the section heading,
   or a subsection heading. It is still a sentence. See
   :doc:`/overview/headings`.

**Verse project**
   A project in which every sentence is verse. A chapter heading at the
   start of a section does not count as prose. A text that mixes prose and
   verse, such as Cædmon's Hymn, is a prose project. A verse project has no
   section heading. Its chapters are named from the start of the text: a
   later chapter offers a chapter heading only after every earlier chapter
   has one on the first sentence of its first section.

**Verse section**
   A section whose sentences are verse. It may have subsection headings.
   Its name in the Section drop-down of the breadcrumb is the line range, ``Lines N-M``. A
   chapter heading does not replace that name.

**Verse Line**
   A poetic line number (or range) attached to a sentence, when the source
   is verse rather than prose.

Words and annotation
---------------------

**Token**
   A single Old English word occurrence in a sentence, in reading order.

**Idiom**
   A multi-token span you treat as one annotation unit, because meaning or
   grammatical role belongs to the phrase as a whole.

**Annotation**
   Your morphological and grammatical analysis of one token or one idiom:
   part of speech, grammatical features, and lexical metadata.

**Root**
   The dictionary headword you assign a word to (e.g. ``sumor``) — not
   "lemma."

**Meaning** and **Sense**
   **Meaning** is the general, dictionary-style gloss of a root. **Sense**
   is the contextual meaning of this specific attested use — narrower, and
   distinct from Meaning.

**Confidence**
   Your certainty that an annotation is correct, 0–100%.

**Incremental Annotation**
   Filling in annotation fields over time — start with just the part of
   speech, add grammatical detail later — rather than all at once.

**Remembered Annotation**
   A saved annotation template for one partially normalized Old English
   spelling, so you don't have to re-enter the same analysis every time
   that spelling recurs. Capitalization, eth and thorn, hyphens, and
   consonant dots count as the same spelling. Length marks still count,
   so ``gē`` and ``ge`` are different.

Notes and translation
-----------------------

**Note**
   Explanatory commentary attached to a token, a span of tokens, or a whole
   sentence.

**Old English Text** / **Modern English Translation**
   The source-language wording and your target-language rendering of a
   sentence (or a whole project, concatenated).

Window and navigation
-----------------------

**Breadcrumb**
   The path at the left of the toolbar: ``Project / Chapter ▾ / Section ▾``.
   The Chapter and Section segments open drop-down menus. With only one
   chapter, the Chapter segment is hidden.

**Go menu**
   The menu with Previous Section, Next Section, Previous Chapter and Next
   Chapter.

**Word details dock**
   The panel that shows the annotation of the selected word. It can be
   docked, detached or closed, and is toggled from **View → Word Details**.

**Search scope**
   The chip in the search field that shows which text a search covers, for
   example ``OE Text``.

**Current Match**
   The search result you are on, shown in orange in Full Translation. Other
   matches are yellow.

Reading and export
--------------------

**Full Translation**
   A table view of an entire project. The Old English and Modern English
   rows are aligned, and a switch chooses Old English only, side by side or
   Modern English only. Notes and annotation details are available in
   context.

**Glossary** (exported)
   An inventory of annotated forms and roots generated for reading,
   especially in PDF export — not the same as this page.

Backup and transfer
---------------------

**Backup**
   An automatic or on-demand copy of your whole project database, kept for
   recovery.

**Project Export** / **Project Import**
   A single project's complete data as a file (**File → Export → Project
   file...** and **File → Import...**), used to share, archive,
   or move that one project between installations — distinct from a
   Backup, which covers everything and is restored rather than imported.
