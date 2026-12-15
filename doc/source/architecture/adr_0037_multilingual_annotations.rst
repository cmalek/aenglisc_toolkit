.. _adr_0037_multilingual_annotations:

===============================================================
ADR 0037 — Support language-specific annotations in one project
===============================================================

:Status: Proposed
:Date: 2026-12-14

Context
=======

Old English texts by Ælfriċ and Wulfstan can contain Latin within a
sentence or passage. A reader needs to annotate individual Latin words
using Latin grammar while working through the surrounding Old English
and writing a single Modern English translation of the sentence. The
same translation workflow should eventually serve projects whose main
source language is Old Norse, Gothic, or Middle High German.

The app already attaches annotations to tokens and translations to
sentences. Its grammar fields and spelling rules assume Old English.
Remembered annotations let readers reuse their own analyses by spelling
across a project, with both project and global scope. Matching by
spelling alone can conflate forms from different languages.

Decision
========

D1 — Assign a source language within the text
---------------------------------------------

Give each project a default source language. Let the reader assign a
different language to one word or a selected range in the source editor.
Every word uses the project default unless it has an explicit
assignment. A language assignment changes how the app handles those
words while preserving the source text, its order, and the single
Modern English translation field per sentence.

Start with Old English projects containing manually marked Latin and
support word-by-word morphology in both languages. The project default
provides a path to standalone projects in further source languages.

D2 — Use built-in language profiles for annotation
--------------------------------------------------

Use the word's effective language to choose the annotation fields,
allowed values, and spelling normalization. Share the editor and common
fields, including lemma, general gloss, and part of speech. Let each
profile supply the grammatical fields and values that make sense for
that language. Extend the existing field catalog so the editor and
annotation details render the same analysis.

The reader assigns languages, enters grammatical analyses, decides
whether an analysis fits each occurrence, supplies the contextual
sense, and writes the Modern English translation. The app presents
fields and choices and can copy analyses the reader has already saved.
The initial workflow uses manual entry and remembered annotations.

D3 — Keep remembered analyses within their language
---------------------------------------------------

Match remembered annotations by effective source language and the
spelling normalized for that language. Keep the existing project and
global scopes. Within a language, prefer a matching project entry over
global entries and fall back to global entries when the project has
none. A match is eligible for bulk apply only when the applicable
scope contains exactly one entry. Skip ambiguous matches and tokens
that already contain meaningful annotation data. Apply eligible matches
only when the reader invokes **Apply Remembered Annotations**, with
undo for the whole batch.

Copy the saved lemma, general gloss, and grammatical analysis. The
contextual sense belongs to the occurrence and is excluded from
remembered entries. An applied analysis stays editable, and bulk apply
leaves the sentence translation untouched.

Consequences
============

- Existing projects and remembered entries acquire Old English as
  their default language. Old English matching retains the spelling
  rules in ADR 0008. Project exports carry source language assignments
  and remembered-entry languages so mixed projects can round-trip.
- Sentence edits preserve language assignments and analyses for
  unaffected words. Reassigning the language of an annotated word
  preserves its analysis, flags it for the reader to review, and can
  be undone. The flagged analysis is ineligible for reuse until the
  reader resolves it.
- Annotation copy, propagation, presets, and glossary grouping need to
  account for language so they do not reuse incompatible grammatical
  data or merge entries from different languages by spelling alone.
- A mixed Old English and Latin sentence should exercise the first
  release end to end. A useful case includes the same spelling in both
  languages, saved analyses in both scopes, an existing contextual
  sense, and a source edit followed by export and reimport.

Alternatives considered
=======================

**One source language per project, with glosses on foreign passages.**
This would simplify standalone language projects, but passage glosses
would leave embedded Latin without word-level morphology.

**Installable language packs.** Independent distribution could become
useful once several profiles exist. Built-in profiles let the first
implementations establish what the languages share before the app
commits to a public extension format.

Related
=======

- :ref:`adr_0005_pos_field_catalog`
- :ref:`adr_0008_partially_normalized_spelling`
- :ref:`adr_0034_scriptorium_remembered_annotations_dialog`
- :doc:`/overview/remembered_annotations`
- :doc:`/overview/translation`
