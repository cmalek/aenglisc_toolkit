# Annotation Guide

## Overview

The Ænglisc Toolkit allows you to add detailed morphological annotations
to tokens in your text. Annotations include Part of Speech (POS), grammatical
features, meaning, and review notes.

For multi-token phrase annotation, see [Idioms Guide](idioms-guide.html).

## Starting an Annotation

1. Select a word in the Old English Text box.
2. Press **Enter** or double-click on the word to open the annotation dialog
3. Select the Part of Speech from the dropdown or use keyboard shortcuts:

   - **N** - Noun
   - **V** - Verb
   - **A** - Adjective
   - **R** - Pronoun
   - **D** - Determiner/Article
   - **B** - Adverb
   - **C** - Conjunction
   - **E** - Preposition
   - **I** - Interjection

## The Annotation Dialog

The word (or idiom) and a one-line summary of its part of speech stay at the
top of the dialog. The buttons stay at the bottom. In between are three
sections:

- **Grammar**: the part of speech, the **Apply preset ▾** button, and the
  grammatical fields for that part of speech (see Annotation Fields by POS
  below).
- **Meaning**: the root, its definition, and the sense in this instance (see
  Meaning and Review Fields below).
- **Review**: your confidence and the TODO toggle.

The dialog has no fixed size. It opens to fit your screen, and on a small
screen the sections scroll while the word at the top and the buttons at the
bottom stay in view. You can resize it.

## Highlighting a Sentence

Select a sentence card, then open **Highlight ▾** in its header and choose **None**, **Part of speech**, **Case** or **Number**. Each word that has the matching annotation gets a coloured tint and a coloured underline. Highlighting does not change your annotations, and it does not interrupt the translation you are typing.

The legend appears under the Old English text while a mode is on. It has one chip for each category that occurs in the sentence:

- Click a chip to hide or show that category. A hollow chip means the category is hidden.
- Click **All** to show every category, or **None** to hide every category.
- The legend shows only on the selected card. When you click another card, the legend on the first card collapses, but its tint and underline stay. Select the card again and the legend returns.

A word whose annotation has **Low confidence** (a confidence below 50) is drawn with a dashed outline and a dashed underline in its category colour instead of a solid underline. A word with no confidence set is not low confidence. When a low-confidence word is the selected word, the amber ring (below) replaces its dashed outline.

Other marks you may see on a word:

- **Amber ring**: marks the word you have selected. It is separate from the orange Current Match in search, and both can appear on one word.
- **Hover**: rest the pointer on a coloured word to see its category, with "(low confidence)" added when that applies.

To end highlighting:

- Choose **None** in **Highlight ▾** to clear the current sentence.
- Choose **View > Clear Highlighting** to reset every sentence at once.
- Choosing **Edit** (the pen icon) on a sentence also ends the highlight on that sentence.

Your highlight settings (the mode and any hidden categories) are remembered for each sentence until you quit the app. They are not saved in the project. Pressing **Esc** does not clear highlighting. Highlighting is not shown in the Full Translation window.

## Multi-token Idioms

When a phrase should be treated as one unit, annotate it as an idiom instead of only as separate token annotations. For the full idiom workflow, see [Idioms Guide](idioms-guide.html).

## Annotation Fields by POS

### Nouns

- **Gender**: Masculine (m), Feminine (f), Neuter (n)
- **Number**: Singular (s), Plural (p)
- **Case**: Nominative (n), Accusative (a), Genitive (g), Dative (d), Instrumental (i)
- **Declension**: Strong (s), Weak (w), Other (o), i-stem (i), u-stem (u), ja-stem (ja), jo-stem (jo), wa-stem (wa), wo-stem (wo), -pu/po

### Verbs

- **Class**: Anomolous (a), Weak Class I (w1), Weak Class II (w2), Weak Class III (w3), Strong Class I-VII (s1-s7)
- **Tense**: Past (p), Present (n)
- **Mood**: Indicative (i), Subjunctive (s), Imperative (imp)
- **Person**: First (1), Second (2), Third (3)
- **Number**: Singular (s), Plural (p)
- **Aspect**: Perfect (p), Progressive (prg), Gnomic (gn)
- **Form**: Finite (f), Infinitive (i), Participle (p)
- **Requires Infinitive**: Marks verbs that govern an infinitive complement, e.g. modal/preterite-present verbs
- **Impersonal**: Marks impersonal verbs
- **Transitivity**: Transitive or intransitive

> **Preterite-present shortcut:** Selecting verb class `preterite-present` auto-enables **Requires Infinitive**. You can manually change it afterward.

### Adjectives

- **Gender**: Masculine (m), Feminine (f), Neuter (n)
- **Number**: Singular (s), Plural (p)
- **Case**: Nominative (n), Accusative (a), Genitive (g), Dative (d), Instrumental (i)
- **Degree**: Positive (p), Comparative (c), Superlative (s)
- **Inflection**: Strong (s), Weak (w)

### Pronouns

- **Type**: Personal (p), Relative (r), Demonstrative (d), Interrogative (i)
- **Gender**: Masculine (m), Feminine (f), Neuter (n)
- **Number**: Singular (s), Plural (p)
- **Case**: Nominative (n), Accusative (a), Genitive (g), Dative (d), Instrumental (i)

### Determiners/Articles

- **Type**: Definite (d), Indefinite (i), Possessive (p), Demonstrative (D)
- **Gender**: Masculine (m), Feminine (f), Neuter (n)
- **Number**: Singular (s), Plural (p)
- **Case**: Nominative (n), Accusative (a), Genitive (g), Dative (d), Instrumental (i)

### Prepositions

- **Governed Case**: Accusative (a), Dative (d), Genitive (g), Instrumental (i)

### Conjunctions

- **Type**: Coordinating (c), Subordinating (s)

### Adverbs

- **Degree**: Positive (p), Comparative (c), Superlative (s)

## Meaning and Review Fields

The **Meaning** section is the same for every part of speech:

- **Root**: Enter the root form of the word (e.g., "sumor")
- **Root definition**: Enter the dictionary definition for the root word (e.g., "time, season"). Long definitions wrap onto more lines as you type, but the definition stays one line of text: pressing **Enter** applies the annotation instead of starting a new line.
- **Sense in this instance**: Enter the contextual sense for this attested use (e.g., "season in this line")

The **Review** section holds:

- **Confidence**: Set confidence level from 0-100% using the slider
- **TODO (needs review)**: Mark annotation as needing review

`Root` and word surface forms are also stored in normalized internal forms for grouping/search:

- lowercase
- no combining-mark diacritics
- internal hyphens removed
- `ð` normalized to `þ`
- OE letters like `æ` and `þ` preserved

These meaning fields are displayed in the token table as "ModE" and "Root" columns.

## Applying Annotations

- Click **Apply** or press **Enter** (or **Ctrl+S**) to save your annotation
- Click **Clear all** to empty every field, in all three sections, and start over
- Click **Save as preset** to keep the current grammatical fields as a preset
  (for nouns, verbs, adjectives, adverbs and determiners)
- Click **Apply preset ▾** to fill the grammatical fields from a preset. The
  menu lists only the presets for the part of speech you chose; choose one to
  apply it. **Manage presets…**, always last in the menu, opens the same
  preset window as **Tools > POS Presets...**. The button is off until you
  choose a part of speech, and always off for remembered annotations
- Click **Cancel** or press **Escape** to discard changes

## Incremental Annotation

You don't need to fill in all fields at once! You can:

1. Start with just the Part of Speech
2. Add grammatical features later
3. Refine annotations as you work through the text

The system remembers your last-used values for each POS type, making it faster to annotate similar tokens.

## Copying an Annotation to Matching Words

Right-click a word that already has an annotation:

- **Propagate annotation** copies that annotation onto other words in the project with the same partially normalized spelling, when those words do not already have an annotation.
- **Force propagate meaning** copies only the Modern English meaning onto other annotations whose root has the same partially normalized spelling.

Partially normalized spelling ignores case, eth and thorn, hyphens, and the dots on `ċ` and `ġ`. Length marks still count, so `gē` does not match `ge`, and `gōd` does not match `god`.

The confirmation is a count. It includes the one source spelling, with its length marks kept, as in `3 words updated to match gōd`. **Force propagate meaning** puts the root's spelling in that same sentence. The dialog does not list the words that changed.

See [Remembered Annotations](remembered-annotations.html) to save a spelling and apply it later.

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, create a backup or JSON export first.

## Back to Start Here

- [Start Here](start-here.html)
- [Remembered Annotations](remembered-annotations.html)
