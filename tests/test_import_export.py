"""Unit tests for ProjectExporter and ProjectImporter."""

import gzip
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from oeapp.db import get_runtime_session
from oeapp.models.annotation import Annotation
from oeapp.models.chapter import Chapter
from oeapp.models.idiom import Idiom
from oeapp.models.note import Note
from oeapp.models.paragraph import Paragraph
from oeapp.models.project import Project
from oeapp.models.section import Section
from oeapp.models.sentence import Sentence
from oeapp.services import import_export as import_export_module
from oeapp.services.import_export import ProjectExporter, ProjectImporter
from oeapp.services.import_export_schema import ProjectExportPayload
from pydantic import ValidationError
from sqlalchemy import select

from tests.conftest import create_test_project

FORBIDDEN_ID_KEYS = {
    "id",
    "project_id",
    "sentence_id",
    "token_id",
    "idiom_id",
    "chapter_id",
    "section_id",
    "paragraph_id",
    "start_token_id",
    "end_token_id",
}


def _assert_no_row_ids(data):
    """Assert recursively that no row ID fields are present."""
    if isinstance(data, dict):
        for key, value in data.items():
            assert key not in FORBIDDEN_ID_KEYS
            _assert_no_row_ids(value)
    elif isinstance(data, list):
        for item in data:
            _assert_no_row_ids(item)


def _build_full_project(db_session) -> Project:
    """Create a project with structure, notes, token and idiom annotations."""
    session = get_runtime_session()
    project = create_test_project(
        db_session,
        text="Se cyning. Þæt scip.",
        name="Full Export Test",
        source="Source",
        translator="Translator",
        notes="Notes",
    )
    sentence = project.sentences[0]
    tokens = sorted(sentence.tokens, key=lambda t: t.order_index)
    token_annotation = Annotation.get_by_token(tokens[0].id, session=session)
    assert token_annotation is not None
    token_annotation.pos = "N"
    token_annotation.gender = "m"
    token_annotation.sense = "contextual use"
    token_annotation.save()

    note = Note(
        sentence_id=sentence.id,
        start_token=tokens[0].id,
        end_token=tokens[1].id,
        note_text_md="Token note",
        note_type="span",
    )
    note.save()

    idiom = Idiom(
        sentence_id=sentence.id,
        start_token_id=tokens[0].id,
        end_token_id=tokens[1].id,
    )
    idiom.save()
    idiom_annotation = Annotation(idiom_id=idiom.id, pos="R")
    idiom_annotation.save()
    db_session.commit()
    return project


def _legacy_verbose_export_size(project: Project, migration_version: str) -> int:
    """Build legacy-style verbose pretty JSON and return size in bytes."""
    project_data = {
        "export_version": "2.0",
        "migration_version": migration_version,
        "project": project.to_json(),
        "sentences": [
            sentence.to_json()
            for sentence in sorted(project.sentences, key=lambda s: s.display_order)
        ],
    }
    payload = ProjectExportPayload.model_validate(project_data)
    legacy_text = json.dumps(payload.model_dump(), indent=2, ensure_ascii=False)
    return len(legacy_text.encode("utf-8"))


class TestProjectExporter:
    """Test cases for ProjectExporter."""

    def test_sanitize_filename(self):
        """Test sanitize_filename() replaces spaces and removes dots."""
        assert ProjectExporter.sanitize_filename("My Project.json") == "My_Projectjson"
        assert ProjectExporter.sanitize_filename("My.Project.json") == "MyProjectjson"

    def test_get_project_success(self, db_session):
        """Test get_project() returns existing project."""
        project = create_test_project(db_session, name="Test Project")
        exporter = ProjectExporter(migration_service=MagicMock())
        retrieved = exporter.get_project(project.id)
        assert retrieved.id == project.id
        assert retrieved.name == "Test Project"

    def test_get_project_not_found(self, db_session):
        """Test get_project() raises ValueError when project not found."""
        exporter = ProjectExporter(migration_service=MagicMock())
        with pytest.raises(ValueError, match="Project with ID 99999 not found"):
            exporter.get_project(99999)

    def test_export_project_json(self, db_session, tmp_path):
        """Test export_project_json() creates JSON file with strict v2 schema."""
        project = _build_full_project(db_session)

        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v123"
        exporter = ProjectExporter(migration_service=mock_migration)

        export_file = tmp_path / "test_export.json"
        exporter.export_project_json(project.id, str(export_file))

        assert export_file.exists()
        with export_file.open("r", encoding="utf-8") as f:
            data = json.load(f)

        assert data["export_version"] == "2.0"
        assert data["migration_version"] == "v123"
        assert data["project"]["name"] == "Full Export Test"
        assert "chapters" in data["project"]
        assert (
            data["project"]["chapters"][0]["sections"][0]["paragraphs"][0]["order"] == 1
        )
        assert len(data["sentences"]) == 2
        assert data["sentences"][0]["text_oe"] == "Se cyning."
        assert "paragraph_ref" in data["sentences"][0]
        assert "idioms" in data["sentences"][0]
        _assert_no_row_ids(data)
        token_annotation = data["sentences"][0]["tokens"][0]["annotation"]
        assert token_annotation["sense"] == "contextual use"
        assert "verb_requires_infinitive" not in token_annotation
        assert "verb_impersonal" not in token_annotation
        assert "verb_transitivity" not in token_annotation

    def test_export_project_json_adds_extension(self, db_session, tmp_path):
        """Test export_project_json() adds .json extension if missing."""
        project = create_test_project(db_session, name="ExtTest")
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        base_path = tmp_path / "export_no_ext"
        exporter.export_project_json(project.id, str(base_path))

        assert Path(str(base_path) + ".json").exists()

    def test_export_project_json_serialization_error(self, db_session, tmp_path):
        """Test export_project_json() handles serialization errors."""
        project = create_test_project(db_session, name="SerialError")
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        with patch("json.dumps", side_effect=TypeError("Not serializable")):
            with pytest.raises(ValueError, match="Failed to serialize project data"):
                exporter.export_project_json(project.id, str(tmp_path / "error.json"))

    def test_export_project_json_writes_gzip_file(self, db_session, tmp_path):
        """Test exporter writes gzip-compressed JSON when filename ends with .gz."""
        project = _build_full_project(db_session)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        export_file = tmp_path / "compressed_export.json.gz"
        exporter.export_project_json(project.id, str(export_file))

        assert export_file.exists()
        with gzip.open(export_file, "rt", encoding="utf-8") as f:
            data = json.load(f)
        assert data["export_version"] == "2.0"
        assert data["project"]["name"] == "Full Export Test"

    def test_export_project_json_compact_flag_false_writes_pretty_json(
        self, db_session, tmp_path
    ):
        """Test compact=False writes sparse but pretty-printed JSON."""
        project = _build_full_project(db_session)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        export_file = tmp_path / "pretty_export.json"
        exporter.export_project_json(project.id, str(export_file), compact=False)
        content = export_file.read_text(encoding="utf-8")

        assert "\n  " in content
        data = json.loads(content)
        assert data["export_version"] == "2.0"

    def test_export_project_json_sparse_omits_none_and_default_values(
        self, db_session, tmp_path
    ):
        """Test default export omits null and schema-default values."""
        project = create_test_project(
            db_session, name="Sparse Export", text="Se cyning."
        )
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        export_file = tmp_path / "sparse_export.json"
        exporter.export_project_json(project.id, str(export_file))
        data = json.loads(export_file.read_text(encoding="utf-8"))

        sentence = data["sentences"][0]
        assert "annotation" not in sentence["tokens"][0]

    def test_export_project_json_reduces_size_for_sparse_projects(
        self, db_session, tmp_path
    ):
        """Test compact sparse export is substantially smaller than legacy verbose export."""
        text = " ".join(["Ic eom cyning." for _ in range(60)])
        project = create_test_project(db_session, name="Size Regression", text=text)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)

        export_file = tmp_path / "size_regression.json"
        exporter.export_project_json(project.id, str(export_file))
        compact_size = export_file.stat().st_size
        legacy_size = _legacy_verbose_export_size(project, "v1")

        assert compact_size < legacy_size
        reduction_ratio = 1 - (compact_size / legacy_size)
        assert reduction_ratio >= 0.40


class TestProjectImporter:
    """Test cases for ProjectImporter."""

    def test_validate_migration_version_success(self):
        """Test validation passes when versions match or no version requirement."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v1"
        importer = ProjectImporter(migration_service=mock_migration)

        importer._validate_migration_version("v1")

        mock_migration.code_migration_version.return_value = None
        importer._validate_migration_version("any")

    def test_validate_migration_version_missing(self):
        """Test validation raises if version is missing in export."""
        importer = ProjectImporter(migration_service=MagicMock())
        with pytest.raises(ValueError, match="Export file missing migration_version"):
            importer._validate_migration_version("")

    def test_validate_migration_version_incompatible(self):
        """Test validation raises if no revision chain found."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "new_v"
        mock_migration.revision_chain.return_value = []

        mock_metadata = MagicMock()
        mock_metadata.get_min_version_for_migration.return_value = None

        importer = ProjectImporter(
            migration_service=mock_migration,
            migration_metadata_service=mock_metadata,
        )

        with pytest.raises(ValueError, match="is not compatible"):
            importer._validate_migration_version("old_v")

    def test_validate_migration_version_min_app_requirement(self):
        """Test validation raises with minimum app version message."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v2"
        mock_migration.revision_chain.return_value = []

        mock_metadata = MagicMock()
        mock_metadata.get_min_version_for_migration.return_value = "0.5.0"

        importer = ProjectImporter(
            migration_service=mock_migration,
            migration_metadata_service=mock_metadata,
        )

        with pytest.raises(ValueError, match="requires at least version 0.5.0"):
            importer._validate_migration_version("v1")

    def test_transform_data_with_mappings(self):
        """Test data transformation applies field mappings."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v2"
        mock_migration.revision_chain.return_value = ["rev1"]

        importer = ProjectImporter(migration_service=mock_migration)
        data = {"project": {"old_name": "Project"}}
        mappings = {"rev1": {"Project": {"old_name": "new_name"}}}

        with patch.object(importer, "_load_field_mappings", return_value=mappings):
            transformed = importer._transform_data(data, "v1")

        assert transformed["project"]["new_name"] == "Project"
        assert "old_name" not in transformed["project"]

    def test_import_project_json_full_round_trip(self, db_session, tmp_path):
        """Test full export -> import -> export round-trip preserves project data."""
        project = _build_full_project(db_session)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        mock_migration.code_migration_version.return_value = "v1"

        exporter = ProjectExporter(migration_service=mock_migration)
        importer = ProjectImporter(migration_service=mock_migration)

        export_file = tmp_path / "roundtrip_export.json"
        exporter.export_project_json(project.id, str(export_file))
        original_data = json.loads(export_file.read_text(encoding="utf-8"))

        project.delete()
        db_session.commit()

        imported_project, renamed = importer.import_project_json(str(export_file))
        assert imported_project.name == "Full Export Test"
        assert not renamed

        reexport_file = tmp_path / "roundtrip_reexport.json"
        exporter.export_project_json(imported_project.id, str(reexport_file))
        reexport_data = json.loads(reexport_file.read_text(encoding="utf-8"))

        assert reexport_data == original_data
        _assert_no_row_ids(reexport_data)

    def test_import_project_json_rejects_legacy_flat_format(self, db_session, tmp_path):
        """Test import rejects legacy sentence payload with paragraph_id."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v1"
        importer = ProjectImporter(migration_service=mock_migration)

        legacy_payload = {
            "export_version": "2.0",
            "migration_version": "v1",
            "project": {
                "name": "Legacy",
                "source": None,
                "translator": None,
                "notes": None,
                "created_at": None,
                "updated_at": None,
                "chapters": [],
            },
            "sentences": [
                {
                    "display_order": 1,
                    "paragraph_id": 123,
                    "text_oe": "legacy",
                    "tokens": [],
                    "notes": [],
                }
            ],
        }
        import_file = tmp_path / "legacy.json"
        import_file.write_text(json.dumps(legacy_payload), encoding="utf-8")

        with pytest.raises(ValueError, match="Invalid project export format"):
            importer.import_project_json(str(import_file))

    def test_import_project_json_rejects_extra_keys(self, db_session, tmp_path):
        """Test strict schema rejects unknown keys in payload."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v1"
        importer = ProjectImporter(migration_service=mock_migration)

        payload = {
            "export_version": "2.0",
            "migration_version": "v1",
            "project": {
                "name": "Imported Project",
                "source": None,
                "translator": None,
                "notes": "Test notes",
                "created_at": None,
                "updated_at": None,
                "chapters": [
                    {
                        "number": 1,
                        "title": None,
                        "paragraphs": [],  # invalid extra key for chapter
                        "sections": [
                            {
                                "number": 1,
                                "title": None,
                                "paragraphs": [{"order": 1}],
                            }
                        ],
                    }
                ],
            },
            "sentences": [],
        }
        import_file = tmp_path / "invalid_extra.json"
        import_file.write_text(json.dumps(payload), encoding="utf-8")

        with pytest.raises(ValueError, match="Invalid project export format"):
            importer.import_project_json(str(import_file))

    def test_import_project_json_invalid_file(self):
        """Test import raises error for missing or invalid files."""
        importer = ProjectImporter(MagicMock())

        with pytest.raises(ValueError, match="not found"):
            importer.import_project_json("nonexistent.json")

        with (
            patch("pathlib.Path.exists", return_value=True),
            patch("pathlib.Path.read_bytes", side_effect=PermissionError("Denied")),
            pytest.raises(ValueError, match="Failed to load"),
        ):
            importer.import_project_json("denied.json")

    def test_import_rejects_reading_text_txt(self, db_session, tmp_path) -> None:
        path = tmp_path / "Beowulf-oe.txt"
        path.write_text("    Hwæt\n5\n", encoding="utf-8")
        with pytest.raises(ValueError, match="Old English Text Export"):
            ProjectImporter().import_project_json(str(path))

    def test_import_rejects_reading_text_dot_text_suffix(
        self, db_session, tmp_path
    ) -> None:
        path = tmp_path / "Beowulf-translation.text"
        path.write_text("    Listen\n5\n", encoding="utf-8")
        with pytest.raises(ValueError, match="Old English Text Export"):
            ProjectImporter().import_project_json(str(path))

    def test_import_rejects_non_json_via_all_files(self, db_session, tmp_path) -> None:
        path = tmp_path / "notes-without-suffix"
        path.write_text("plain reading copy", encoding="utf-8")
        with pytest.raises(ValueError, match="Old English Text Export"):
            ProjectImporter().import_project_json(str(path))

    def test_import_project_json_accepts_gzip_with_non_gz_extension(
        self, db_session, tmp_path
    ):
        """Test importer uses magic header detection even when extension is not .gz."""
        project = _build_full_project(db_session)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        mock_migration.code_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)
        importer = ProjectImporter(migration_service=mock_migration)

        export_file = tmp_path / "source.json"
        exporter.export_project_json(project.id, str(export_file))
        payload_bytes = export_file.read_bytes()
        disguised_file = tmp_path / "payload.bin"
        disguised_file.write_bytes(gzip.compress(payload_bytes))

        project.delete()
        db_session.commit()

        imported_project, _renamed = importer.import_project_json(str(disguised_file))
        assert imported_project.name == "Full Export Test"

    def test_import_project_json_accepts_plain_json_with_gz_extension(
        self, db_session, tmp_path
    ):
        """Test importer falls back to plain JSON parsing if content is not gzip."""
        project = _build_full_project(db_session)
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        mock_migration.code_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)
        importer = ProjectImporter(migration_service=mock_migration)

        export_file = tmp_path / "source.json"
        exporter.export_project_json(project.id, str(export_file))
        disguised_file = tmp_path / "not_really_gzip.gz"
        disguised_file.write_text(
            export_file.read_text(encoding="utf-8"), encoding="utf-8"
        )

        project.delete()
        db_session.commit()

        imported_project, _renamed = importer.import_project_json(str(disguised_file))
        assert imported_project.name == "Full Export Test"

    def test_import_project_json_accepts_token_annotation_null(
        self, db_session, tmp_path
    ):
        """Test importer accepts token annotation set to null."""
        mock_migration = MagicMock()
        mock_migration.code_migration_version.return_value = "v1"
        importer = ProjectImporter(migration_service=mock_migration)

        payload = {
            "export_version": "2.0",
            "migration_version": "v1",
            "project": {
                "name": "Null Annotation",
                "source": None,
                "translator": None,
                "notes": None,
                "created_at": None,
                "updated_at": None,
                "chapters": [
                    {
                        "number": 1,
                        "title": None,
                        "sections": [
                            {
                                "number": 1,
                                "title": None,
                                "paragraphs": [{"order": 1}],
                            }
                        ],
                    }
                ],
            },
            "sentences": [
                {
                    "display_order": 1,
                    "text_oe": "Se cyning.",
                    "text_modern": None,
                    "paragraph_ref": {
                        "chapter_number": 1,
                        "section_number": 1,
                        "paragraph_order": 1,
                    },
                    "tokens": [
                        {
                            "order_index": 0,
                            "surface": "Se",
                            "annotation": None,
                        },
                        {
                            "order_index": 1,
                            "surface": "cyning",
                        },
                    ],
                    "notes": [],
                    "idioms": [],
                }
            ],
        }
        import_file = tmp_path / "null_annotation.json"
        import_file.write_text(json.dumps(payload), encoding="utf-8")

        project, _renamed = importer.import_project_json(str(import_file))
        assert project.name == "Null Annotation"

    def test_round_trip_preserves_verse_spans_and_auto_titles(
        self, db_session, tmp_path
    ):
        """Verse span metadata and title_auto flags should survive export/import."""
        session = get_runtime_session()
        project = Project(name="Verse Roundtrip")
        project.save()
        chapter = Chapter.create(
            project_id=project.id,
            number=1,
            title="Auto Prose Header ....",
            title_auto=True,
            session=session,
        )
        section = Section.create(
            chapter_id=chapter.id,
            number=1,
            title="Lines 1-5",
            title_auto=True,
            session=session,
        )
        paragraph = Paragraph(section_id=section.id, order=1)
        db_session.add(paragraph)
        db_session.flush()
        Sentence.create(
            project_id=project.id,
            display_order=1,
            text_oe="Hwæt!\nwē Gār-Dena",
            paragraph_id=paragraph.id,
            verse_line_start=1,
            verse_line_end=5,
            session=session,
        )
        db_session.commit()

        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        mock_migration.code_migration_version.return_value = "v1"
        exporter = ProjectExporter(migration_service=mock_migration)
        importer = ProjectImporter(migration_service=mock_migration)

        export_file = tmp_path / "verse_roundtrip.json"
        exporter.export_project_json(project.id, str(export_file))
        exported = json.loads(export_file.read_text(encoding="utf-8"))

        assert exported["project"]["chapters"][0]["title_auto"] is True
        assert exported["project"]["chapters"][0]["sections"][0]["title_auto"] is True
        assert exported["sentences"][0]["verse_line_start"] == 1
        assert exported["sentences"][0]["verse_line_end"] == 5

        project.delete()
        db_session.commit()
        imported_project, was_renamed = importer.import_project_json(str(export_file))
        assert was_renamed is False

        imported_chapter = imported_project.chapters[0]
        imported_section = imported_chapter.sections[0]
        imported_sentence = imported_project.sentences[0]
        assert imported_chapter.title_auto is True
        assert imported_section.title_auto is True
        assert imported_sentence.verse_line_start == 1
        assert imported_sentence.verse_line_end == 5
        assert imported_sentence.reference_label == "Verse: 1-5"

    def test_load_field_mappings_io_error(self):
        """Test _load_field_mappings handles errors gracefully."""
        importer = ProjectImporter(MagicMock())
        with patch("pathlib.Path.exists", return_value=True):
            with patch("pathlib.Path.open", side_effect=OSError):
                assert importer._load_field_mappings() == {}

        with (
            patch("pathlib.Path.exists", return_value=True),
            patch(
                "pathlib.Path.open",
                side_effect=json.JSONDecodeError("msg", "doc", 0),
            ),
        ):
            assert importer._load_field_mappings() == {}

    def _export_titled_project(self, db_session, tmp_path, name):
        """
        Export a two-sentence project whose chapter has an official title.

        Args:
            db_session: SQLAlchemy session
            tmp_path: Directory for the export file
            name: Project name

        Returns:
            The importer, the export file path and the exported payload

        """
        project = create_test_project(
            db_session, text="Se cyning. Þæt scip.", name=name
        )
        chapter = project.chapters[0]
        chapter.title = "Beowulf"
        chapter.title_auto = False
        db_session.commit()
        mock_migration = MagicMock()
        mock_migration.db_migration_version.return_value = "v1"
        mock_migration.code_migration_version.return_value = "v1"
        export_file = tmp_path / f"{name}.json"
        ProjectExporter(migration_service=mock_migration).export_project_json(
            project.id, str(export_file)
        )
        data = json.loads(export_file.read_text(encoding="utf-8"))
        project.delete()
        db_session.commit()
        return ProjectImporter(migration_service=mock_migration), export_file, data

    def test_import_without_heading_role_promotes_official_title(
        self, db_session, tmp_path
    ):
        """A file with no heading_role key gets its official title promoted."""
        importer, export_file, data = self._export_titled_project(
            db_session, tmp_path, "Promote"
        )
        for sentence in data["sentences"]:
            sentence.pop("heading_role", None)
        export_file.write_text(json.dumps(data), encoding="utf-8")
        project, _ = importer.import_project_json(str(export_file))
        sentences = sorted(project.sentences, key=lambda s: s.display_order)
        assert [s.text_oe for s in sentences][0] == "Beowulf"
        assert sentences[0].heading_role == "chapter"
        assert len(sentences) == 3

    def test_import_with_heading_role_does_not_insert(self, db_session, tmp_path):
        """A file that carries a heading_role is imported as written."""
        importer, export_file, data = self._export_titled_project(
            db_session, tmp_path, "Keyed"
        )
        data["sentences"][1]["heading_role"] = "section"
        export_file.write_text(json.dumps(data), encoding="utf-8")
        project, _ = importer.import_project_json(str(export_file))
        sentences = sorted(project.sentences, key=lambda s: s.display_order)
        assert len(sentences) == 2
        assert sentences[1].heading_role == "section"

    def test_import_explicit_null_heading_role_does_not_promote(
        self, db_session, tmp_path
    ):
        """An explicit null heading_role still counts as having the key."""
        importer, export_file, data = self._export_titled_project(
            db_session, tmp_path, "Nulled"
        )
        for sentence in data["sentences"]:
            sentence["heading_role"] = None
        export_file.write_text(json.dumps(data), encoding="utf-8")
        project, _ = importer.import_project_json(str(export_file))
        assert len(project.sentences) == 2


def _raise_validation_error(_data):
    """Fake schema validation that fails with a real pydantic ValidationError."""
    errors = [{"type": "missing", "loc": ("project",), "input": {}}]
    title = "ProjectExportPayload"
    raise ValidationError.from_exception_data(title, errors)


def _unbuildable_chain_importer(min_version):
    """Importer whose migration chain cannot be built (boundary fakes only)."""
    migration = MagicMock()
    migration.code_migration_version.return_value = "code_v"
    migration.revision_chain.side_effect = RuntimeError("no path")
    metadata = MagicMock()
    metadata.get_min_version_for_migration.return_value = min_version
    return ProjectImporter(
        migration_service=migration, migration_metadata_service=metadata
    )


def _same_version_migration():
    """Migration service fake whose code version matches the export."""
    migration = MagicMock()
    migration.db_migration_version.return_value = "v1"
    migration.code_migration_version.return_value = "v1"
    return migration


def _write_real_export(db_session, path, name, migration_version="v1"):
    """
    Export a real two-sentence project to ``path``, then delete the project.

    Args:
        db_session: SQLAlchemy session
        path: Export file path (``.gz`` suffix writes gzip)
        name: Project name
        migration_version: Migration version recorded in the export

    Returns:
        The exported payload

    """
    project = create_test_project(db_session, text="Se cyning. Þæt scip.", name=name)
    migration = MagicMock()
    migration.db_migration_version.return_value = migration_version
    ProjectExporter(migration_service=migration).export_project_json(
        project.id, str(path)
    )
    raw = path.read_bytes()
    if path.suffix == ".gz":
        raw = gzip.decompress(raw)
    project.delete()
    db_session.commit()
    return json.loads(raw)


def _project_names(db_session):
    """Sorted names of every project in the database."""
    return sorted(db_session.scalars(select(Project.name)).all())


class TestImportExportFailurePaths:
    """One test per except/raise node in ``oeapp/services/import_export.py``."""

    def test_export_wraps_payload_validation_failure(
        self, db_session, tmp_path, monkeypatch
    ):
        """Except 130 + raise 132: schema failure becomes a plain ValueError."""
        project = create_test_project(db_session, name="BadPayload")
        migration = MagicMock()
        migration.db_migration_version.return_value = "v1"
        monkeypatch.setattr(
            ProjectExportPayload, "model_validate", _raise_validation_error
        )
        target = tmp_path / "bad.json"

        with pytest.raises(ValueError, match="Failed to validate export data") as info:
            ProjectExporter(migration_service=migration).export_project_json(
                project.id, str(target)
            )

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is ValidationError
        assert str(info.value).startswith("Failed to validate export data:")
        assert not target.exists()

    def test_export_wraps_write_failure(self, db_session, tmp_path):
        """Except 152 + raise 154: an unwritable path becomes a ValueError."""
        project = create_test_project(db_session, name="NoDir")
        migration = MagicMock()
        migration.db_migration_version.return_value = "v1"
        target = tmp_path / "missing_dir" / "out.json"

        with pytest.raises(ValueError, match="Failed to write export file") as info:
            ProjectExporter(migration_service=migration).export_project_json(
                project.id, str(target)
            )

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is FileNotFoundError
        assert str(info.value).startswith("Failed to write export file:")

    def test_import_rejects_corrupt_gzip(self, db_session, tmp_path):
        """Except 262 + raise 267: a truncated gzip export is not imported."""
        path = tmp_path / "Truncated.json.gz"
        _write_real_export(db_session, path, "Truncated")
        raw = path.read_bytes()
        path.write_bytes(raw[: len(raw) // 2])
        before = _project_names(db_session)
        importer = ProjectImporter(migration_service=_same_version_migration())

        with pytest.raises(ValueError, match="Failed to load project data") as info:
            importer.import_project_json(str(path))

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is EOFError
        assert str(info.value).startswith("Failed to load project data from file:")
        assert _project_names(db_session) == before
        assert "Truncated" not in before

    def test_import_rejects_non_utf8_content(self, db_session, tmp_path):
        """Except 274 + raise 276: an export with undecodable bytes is rejected."""
        path = tmp_path / "Binary.json"
        _write_real_export(db_session, path, "Binary")
        raw = path.read_bytes()
        assert b'"Binary"' in raw
        path.write_bytes(raw.replace(b'"Binary"', b'"Bin\xffary"', 1))
        before = _project_names(db_session)
        importer = ProjectImporter(migration_service=_same_version_migration())

        with pytest.raises(ValueError, match="Failed to load project data") as info:
            importer.import_project_json(str(path))

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is UnicodeDecodeError
        assert str(info.value).startswith("Failed to load project data from file:")
        assert _project_names(db_session) == before
        assert "Binary" not in before

    def test_import_with_unbuildable_chain_names_the_minimum_version(
        self, db_session, tmp_path
    ):
        """Except 329 + raise 340: chain failure reports the minimum version."""
        path = tmp_path / "NeedsUpgrade.json"
        _write_real_export(db_session, path, "NeedsUpgrade", "old_v")
        before = _project_names(db_session)
        importer = _unbuildable_chain_importer("1.2.0")

        with pytest.raises(ValueError, match="requires at least version") as info:
            importer.import_project_json(str(path))

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is RuntimeError
        assert str(info.value.__cause__) == "no path"
        assert "requires at least version 1.2.0" in str(info.value)
        assert _project_names(db_session) == before
        assert "NeedsUpgrade" not in before

    def test_import_with_unbuildable_chain_and_no_minimum_is_incompatible(
        self, db_session, tmp_path
    ):
        """Raise 345: chain failure without a minimum version is incompatible."""
        path = tmp_path / "Orphan.json"
        _write_real_export(db_session, path, "Orphan", "old_v")
        before = _project_names(db_session)
        importer = _unbuildable_chain_importer(None)

        with pytest.raises(ValueError, match="is not compatible") as info:
            importer.import_project_json(str(path))

        assert type(info.value) is ValueError
        assert type(info.value.__cause__) is RuntimeError
        assert str(info.value) == (
            "Migration version old_v is not compatible with "
            "the current application version."
        )
        assert "requires at least version" not in str(info.value)
        assert _project_names(db_session) == before
        assert "Orphan" not in before

    def test_import_survives_an_unreadable_chain_during_transform(
        self, db_session, tmp_path
    ):
        """
        Except 372: a chain lookup KeyError in the transform step is ignored.

        The version check sees a buildable chain; the second lookup, made by
        the field-mapping step, raises ``KeyError``. The import still goes
        ahead with the payload untouched.
        """
        path = tmp_path / "Unmapped.json"
        data = _write_real_export(db_session, path, "Unmapped", "old_v")
        migration = MagicMock()
        migration.db_migration_version.return_value = "old_v"
        migration.code_migration_version.return_value = "code_v"
        migration.revision_chain.side_effect = [["rev1"], KeyError("old_v")]
        importer = ProjectImporter(migration_service=migration)

        project, renamed = importer.import_project_json(str(path))

        chain_lookups = [c.args for c in migration.revision_chain.call_args_list]
        assert chain_lookups == [("old_v", "code_v"), ("old_v", "code_v")]
        assert project.name == "Unmapped"
        assert not renamed
        assert _project_names(db_session) == ["Unmapped"]
        reexport = tmp_path / "Unmapped-again.json"
        ProjectExporter(migration_service=migration).export_project_json(
            project.id, str(reexport)
        )
        assert json.loads(reexport.read_text(encoding="utf-8")) == data

    def test_import_rejects_malformed_values_mapping(
        self, db_session, tmp_path, monkeypatch
    ):
        """Raise 427: a non-dict ``values`` section in field mappings is rejected."""
        path = tmp_path / "Malformed.json"
        _write_real_export(db_session, path, "Malformed", "old_v")
        etc_dir = tmp_path / "etc"
        etc_dir.mkdir()
        (etc_dir / "field_mappings.json").write_text(
            json.dumps({"rev1": {"values": "not-a-dict"}}), encoding="utf-8"
        )
        fake_module = tmp_path / "services" / "import_export.py"
        monkeypatch.setattr(import_export_module, "__file__", str(fake_module))
        migration = MagicMock()
        migration.code_migration_version.return_value = "code_v"
        migration.revision_chain.return_value = ["rev1"]
        before = _project_names(db_session)
        importer = ProjectImporter(migration_service=migration)

        with pytest.raises(ValueError, match="Malformed values mapping") as info:
            importer.import_project_json(str(path))

        assert type(info.value) is ValueError
        assert str(info.value) == "Malformed values mapping: 'not-a-dict'"
        assert _project_names(db_session) == before
        assert "Malformed" not in before

    @pytest.mark.usefixtures("db_session")
    def test_paragraph_lookup_for_a_missing_project_raises(self):
        """
        Raise 582: paragraph lookup for an unknown project raises.

        This stays a direct call: ``import_project_json`` only builds the
        lookup for the project it has just created and flushed, so the
        public entry point cannot reach this raise.
        """
        with pytest.raises(ValueError, match="not found") as info:
            ProjectImporter(MagicMock())._build_paragraph_lookup(999999)

        assert type(info.value) is ValueError
        assert str(info.value) == "Project with ID 999999 not found"
