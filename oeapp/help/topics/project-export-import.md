# Project Export/Import

## Overview

The Ænglisc Toolkit allows you to export and import entire projects in JSON format. This is useful for:

- Sharing projects with others
- Moving projects between computers
- Archiving completed projects

Project Export JSON is Toolkit interchange format — not a **Backup** (whole-database recovery).

## Three Types of Export

The application offers three main export paths: DOCX, Full Translation PDF, and the project file and reading-text items. All except the PDF are in the **File → Export** submenu.

DOCX export, project export, project import, reading-text export, and Backup Now show a progress dialog and wait until the job finishes. The application does not freeze. Automatic backup does not show a dialog.

### DOCX Export

- **Location**: **File → Export → DOCX...** (or **Ctrl+Shift+E**)
- **Format**: Microsoft Word document (.docx)
- **Purpose**: Creating formatted documents for reading, printing, or sharing
- **Content**: Formatted text with annotations displayed as superscripts/subscripts
- **Use when**: You want a readable and writable Word document with your annotations

### PDF Export (Full Translation Window)

- **Location**: Full Translation window toolbar → **Export PDF**
- **Format**: PDF document (.pdf)
- **Purpose**: High-fidelity side-by-side presentation for reading/printing
- **Content**:

    - Landscape layout
    - Side-by-side Old English and Modern English columns
    - Real footnotes anchored in the Old English flow
    - Project "About this text" section (if present)
    - Glossary section generated from token annotations

- **Use when**: You want a polished publication-style copy

### Project file and reading-text export

- **Location**: **File → Export**
- **Items**:
  - **Project file...** — JSON (optionally `.json.gz`). Complete project data for sharing between Toolkit installations or archiving that project. This is a Project Export; it can be imported. Default name: `my_project.json`.
  - **Old English...** — UTF-8 `.txt` reading copy of the Old English text (official titles, verse indent, a line number every five verse lines). No notes or annotations. Default name: `my_project-oe.txt`. Disabled when the project has no sentences. A sentence whose Old English text is blank still counts.
  - **Translation...** — UTF-8 `.txt` reading copy of the Modern English translation (same layout rules; empty sentences stay empty). Default name: `my_project-translation.txt`. Disabled when no sentence has a Modern English translation. A translation that is only spaces does not count.
- **Not for**: side-by-side reading (use **File → Export → DOCX...** or Full Translation → Export PDF).
- **Import**: only Project file JSON / `.json.gz`. Old English and Translation `.txt` files cannot recreate a project.

## Exporting a Project

### Project file export

1. Open the project you want to export
2. Go to **File → Export → Project file...**
3. Choose a location to save the file
4. The default filename is based on your project name (e.g., `my_project.json`)
5. Optionally save as `my_project.json.gz` for a much smaller compressed file
6. Click **Save**

The Project file export includes:

- Project name and metadata
- All sentences in order
- All words for each sentence
- All annotations (POS, grammatical features, metadata)
- All notes attached to sentences
- Migration version information

### Export File Format

The exported JSON file contains:

- **export_version**: Version of the export format
- **migration_version**: Database schema version
- **project**: Project information (name, dates, etc.)
- **sentences**: Array of all sentences with their tokens and annotations

The JSON export is optimized for size while remaining machine-readable:

- Fields that are `null` are omitted
- Fields equal to schema defaults are omitted
- Omitted fields are reconstructed during import using schema defaults
- The default `.json` output is compact (minified) JSON
- `.json.gz` stores the same JSON payload inside gzip compression

## Importing a Project

### Step-by-Step Instructions

1. Go to **File → Import...**
2. Select the Project Export file you want to import (`.json` or `.json.gz`)
3. Click **Open**
4. The project will be imported into your database

Import accepts only Project Export JSON: plain `.json` files and gzip-compressed `.json.gz` files.

If you select an Old English Text Export or Translation Export `.txt` file, import fails with an error explaining that those reading copies cannot be imported. Choose a `.json` or `.json.gz` Project file instead.

### What Happens During Import

1. **Version Check**: The application checks if the export file is compatible with the current version
2. **Data Transformation**: If needed, field names are updated to match the current database structure
3. **Project Creation**: A new project is created with the imported data
4. **Name Resolution**: If a project with the same name already exists, the imported project is renamed with a number suffix (e.g., "My Project (1)")

### After Import

After importing, you'll see a dialog asking if you want to:

- **Open the imported project**: Switch to viewing the newly imported project
- **Keep current project open**: Continue working on your current project

The imported project is now available in your project list and can be opened anytime.

## Version Compatibility

The import system handles version differences automatically:

- **Same version**: Import works immediately
- **Older version**: Field mappings are applied to update the data structure
- **Incompatible version**: You'll see an error message explaining what version is required

If you see a compatibility error, you may need to:

- Upgrade the application to a newer version
- Export from the original application using a newer version
- Contact support if the versions are too far apart

## Use Cases

### Sharing Projects

1. Export your project to JSON
2. Share the JSON file with another person
3. They import it using **File → Import...**
4. Both of you now have identical copies

### Archiving projects outside the database

Database **Backup** (whole-database recovery) is separate from Project Export. To keep a portable copy of one project:

1. Export important projects with **File → Export → Project file...**
2. Store the JSON files in a safe location (cloud storage, external drive, etc.)
3. Import them later if needed

### Moving Between Computers

1. Export your projects on the old computer
2. Copy the JSON files to the new computer
3. Import the projects on the new computer
4. All your annotations and notes are preserved

### Archiving Completed Projects

1. Export finished projects to JSON
2. Store the JSON files in an archive folder
3. You can delete the projects from the application to save space
4. Re-import them later if you need to review or modify them

## Important Notes

- **Complete Export**: JSON export includes everything - you can't export just part of a project
- **File Size**: Exports are compact by default and can be compressed further using `.json.gz`
- **No Data Loss**: All annotations, notes, and metadata are preserved in the export
- **One Project Per File**: Each JSON file contains exactly one project
- **Conflicting remembered spellings**: If the file contains two remembered annotations that match (for example `ðæt` and `þæt`), both are imported. The import dialog names them. Delete one of them. **Apply Remembered Annotations** will not use that spelling until you do.
- **Readable Format**: JSON remains text-based and language-agnostic; use `.json` for readability and `.json.gz` for the smallest Project Export files
- **Reading-text exports**: Old English and Translation `.txt` files from **File → Export** are for sharing plain text only; they cannot be imported back into the Toolkit

## Troubleshooting

**Problem**: Import fails with "migration version incompatible" error

- **Solution**: Upgrade the application to the required version, or export from a newer version of the application

**Problem**: Imported project has a different name than expected

- **Solution**: This happens when a project with that name already exists. The system automatically renames it with a number suffix. You can rename it later if needed.

**Problem**: Can't find the export file

- **Solution**: Check the location where you saved it. The default location is usually your Documents folder or the last location you used.

**Problem**: Import seems to work but project is empty

- **Solution**: This shouldn't happen - contact support. The export includes all data, so if the import succeeds, all data should be present.

## Best Practices

1. **Regular Project file exports**: Export important projects periodically as portable archives
2. **Version Control**: Keep track of which application version created each export
3. **File Naming**: Use descriptive names when exporting (e.g., `beowulf_complete_2024-01-15.json`)
4. **Storage**: Store exported JSON files in multiple locations for safety
5. **Test Imports**: Periodically test importing your exports to ensure they work correctly

## Undo Support

> **Undo support:** Many in-editor operations are undoable with `Ctrl+Z` or `Alt+Backspace` (and redo with `Ctrl+Y`, `Ctrl+Shift+Z`, or `Alt+Shift+Backspace`), but project-level destructive actions are not always undoable. When in doubt, run database Backup or export a Project file first.

## Back to Start Here

- [Start Here](start-here.html)
