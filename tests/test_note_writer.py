import pytest

import config
import note_writer


@pytest.fixture
def note(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(config, "NOTE_TAGS", ["meeting", "weekly"])
    return note_writer.MeetingNote(title="Team Sync: Q3")


def test_filename_is_filesystem_safe(note, tmp_path):
    assert note.path.parent == tmp_path
    assert ":" not in note.path.name
    assert note.path.name.endswith("Team Sync- Q3.md")


def test_merge_deduplicates_case_and_whitespace_insensitively(note):
    note.merge({"key_points": ["Ship by Friday"], "action_items": [{"task": "Write report"}]})
    note.merge({
        "key_points": ["ship  BY friday", "New point"],
        "action_items": [{"task": "write REPORT"}, {"task": ""}],
        "decisions": ["Go"],
        "questions": ["Why?"],
    })
    assert note.key_points == ["Ship by Friday", "New point"]
    assert [a["task"] for a in note.action_items] == ["Write report"]
    assert note.decisions == ["Go"]
    assert note.questions == ["Why?"]


def test_write_renders_frontmatter_sections_and_transcript(note):
    note.add_transcript("hello everyone")
    note.merge({"action_items": [{"task": "Send deck", "owner": "Isha", "deadline": "Fri"}]})
    note.write()
    md = note.path.read_text(encoding="utf-8")
    assert md.startswith("---\ntype: meeting\n")
    assert "tags:\n  - meeting\n  - weekly\n---" in md
    assert "# Team Sync: Q3" in md
    assert "- [ ] Send deck — Isha, due Fri" in md
    assert "### Decisions\n\n_(none yet)_" in md
    assert "] hello everyone" in md
    assert not note.path.with_suffix(".md.tmp").exists()


def test_write_overwrites_previous_version(note):
    note.write()
    note.merge({"key_points": ["Later point"]})
    note.write()
    assert "- Later point" in note.path.read_text(encoding="utf-8")
