"""파일 저장·불러오기·최근 파일·라이브러리·설정 테스트."""
from __future__ import annotations

import json

import pytest

from models.action import Action, ActionType
from models.config import AppSettings, HotkeySettings, RecordingOptions
from models.macro import Macro, PlaybackOptions
from storage import macro_file as MF
from storage.macro_file import (
    EXTENSION,
    MacroFileError,
    MacroFileStore,
    MacroLibrary,
    RecentFiles,
    ensure_extension,
    macro_from_dict,
    macro_to_dict,
    sanitize_filename,
    summarize_macro,
)
from storage.settings import SettingsStore


# ------------------------------------------------------------------ 저장/불러오기
def test_save_and_load_roundtrip(tmp_path, sample_macro):
    path = tmp_path / "테스트.ocmacro"
    saved = MacroFileStore.save(sample_macro, path)
    assert saved == path and saved.exists()
    loaded = MacroFileStore.load(path)
    assert loaded.name == sample_macro.name
    assert loaded.resolution == sample_macro.resolution
    assert len(loaded.actions) == len(sample_macro.actions)
    assert loaded.actions[3].scroll_amount == -3
    assert loaded.actions[5].modifiers == ["ctrl"]
    assert loaded.playback.repeat_mode == "count"
    assert loaded.playback.repeat_count == 2
    assert loaded.playback.repeat_interval_ms == 100
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["format"] == "ocmacro"
    assert raw["schema_version"] == 1


def test_save_appends_extension(tmp_path, sample_macro):
    saved = MacroFileStore.save(sample_macro, tmp_path / "noext")
    assert saved.name == "noext" + EXTENSION
    assert saved.exists()
    assert ensure_extension("a/b/c").name == "c.ocmacro"
    assert ensure_extension("a/b/c.ocmacro").name == "c.ocmacro"


def test_save_leaves_no_temp_file(tmp_path, sample_macro):
    path = tmp_path / "x.ocmacro"
    MacroFileStore.save(sample_macro, path)
    MacroFileStore.save(sample_macro, path)  # 덮어쓰기
    assert [p.name for p in tmp_path.iterdir()] == ["x.ocmacro"]


def test_load_missing_file_raises_korean_error(tmp_path):
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.load(tmp_path / "없는파일.ocmacro")
    assert "찾을 수 없습니다" in str(ei.value)


def test_load_folder_raises(tmp_path):
    with pytest.raises(MacroFileError):
        MacroFileStore.load(tmp_path)


def test_load_broken_json_is_rejected(tmp_path):
    p = tmp_path / "broken.ocmacro"
    p.write_text("{ this is not json", encoding="utf-8")
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.load(p)
    assert "JSON" in str(ei.value) or "불러올 수 없습니다" in str(ei.value)


def test_load_rejects_non_macro_json(tmp_path):
    p = tmp_path / "other.ocmacro"
    p.write_text(json.dumps({"hello": "world"}), encoding="utf-8")
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.load(p)
    assert "검증" in str(ei.value) or "ocmacro" in str(ei.value)


def test_load_rejects_bad_action_payload(tmp_path, sample_macro):
    d = macro_to_dict(sample_macro)
    d["actions"][0]["type"] = "exec_python"
    p = tmp_path / "bad.ocmacro"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.load(p)
    assert "지원하지 않는 동작 유형" in str(ei.value)


def test_load_rejects_oversized_file(tmp_path, sample_macro, monkeypatch):
    p = tmp_path / "big.ocmacro"
    MacroFileStore.save(sample_macro, p)
    monkeypatch.setattr(MF, "MAX_FILE_BYTES", 50)
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.load(p)
    assert "크기가 너무 큽니다" in str(ei.value)


def test_save_rejects_invalid_macro(tmp_path, sample_macro):
    bad = sample_macro.clone()
    bad.actions[0].x = -99
    with pytest.raises(MacroFileError) as ei:
        MacroFileStore.save(bad, tmp_path / "bad.ocmacro")
    assert "저장할 수 없습니다" in str(ei.value)
    assert not (tmp_path / "bad.ocmacro").exists()


def test_export_and_import_roundtrip(tmp_path, sample_macro):
    path = MacroFileStore.export(sample_macro, tmp_path / "공유용")
    assert path.suffix == EXTENSION
    imported = MacroFileStore.import_macro(path)
    assert imported.name == sample_macro.name
    assert len(imported.actions) == len(sample_macro.actions)
    # 내보낸 뒤 원본 조작이 파일에 영향 없음
    sample_macro.name = "바뀜"
    assert MacroFileStore.load(path).name == "테스트 매크로"


def test_validate_file_reports_errors(tmp_path, sample_macro):
    good = tmp_path / "good.ocmacro"
    MacroFileStore.save(sample_macro, good)
    assert MacroFileStore.validate_file(good) == []
    bad = tmp_path / "bad.ocmacro"
    bad.write_text('{"format": "ocmacro"}', encoding="utf-8")
    assert MacroFileStore.validate_file(bad)


def test_macro_from_dict_raises_file_error():
    with pytest.raises(MacroFileError):
        macro_from_dict({"format": "ocmacro", "schema_version": 1})


def test_summarize_macro(sample_macro):
    s = summarize_macro(sample_macro)
    assert s["name"] == "테스트 매크로"
    assert s["action_count"] == len(sample_macro.actions)
    assert s["type_counts"]["click"] == 1
    assert s["resolution"] == (1920, 1080)


# ------------------------------------------------------------------ 최근 파일
def test_recent_files_add_dedupe_and_limit(tmp_path):
    rec = RecentFiles(max_items=3)
    for i in range(4):
        rec.add(tmp_path / f"f{i}.ocmacro")
    items = rec.items()
    assert len(items) == 3
    assert items[0].endswith("f3.ocmacro")
    rec.add(tmp_path / "f2.ocmacro")
    assert rec.items()[0].endswith("f2.ocmacro")
    assert len(rec.items()) == 3
    rec.remove(tmp_path / "f2.ocmacro")
    assert all(not p.endswith("f2.ocmacro") for p in rec.items())
    rec.clear()
    assert rec.items() == []


def test_recent_files_existing_filters_missing(tmp_path):
    (tmp_path / "a.ocmacro").write_text("x")
    rec = RecentFiles([str(tmp_path / "a.ocmacro"), str(tmp_path / "missing.ocmacro")])
    assert rec.existing() == [str((tmp_path / "a.ocmacro").resolve())]


def test_recent_files_init_keeps_order():
    rec = RecentFiles(["a.ocmacro", "b.ocmacro"])
    assert rec.items()[0].endswith("b.ocmacro")


# ------------------------------------------------------------------ 라이브러리
def test_library_save_copy_unique_names_and_list(tmp_path, sample_macro):
    lib = MacroLibrary(user_dir=tmp_path / "user", bundled_dir=tmp_path / "bundled")
    p1 = lib.save_copy(sample_macro)
    p2 = lib.save_copy(sample_macro)
    assert p1 != p2 and p1.exists() and p2.exists()
    entries = lib.list_entries()
    assert len(entries) == 2
    assert all(e.source == "user" for e in entries)
    assert entries[0].action_count == len(sample_macro.actions)


def test_library_lists_bundled_examples(tmp_path, sample_macro):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    MacroFileStore.save(sample_macro, bundled / "ex.ocmacro")
    (bundled / "broken.ocmacro").write_text("bad", encoding="utf-8")
    lib = MacroLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    entries = lib.list_entries()
    assert len(entries) == 1
    assert entries[0].source == "example"


def test_library_delete_rename_duplicate(tmp_path, sample_macro):
    lib = MacroLibrary(user_dir=tmp_path / "user", bundled_dir=tmp_path / "bundled")
    p = lib.save_copy(sample_macro, "내 매크로")
    renamed = lib.rename(p, "바뀐 이름")
    assert renamed.exists() and not p.exists()
    assert MacroFileStore.load(renamed).name == "바뀐 이름"
    copy = lib.duplicate(renamed)
    assert copy.exists() and copy != renamed
    lib.delete(copy)
    assert not copy.exists()


def test_library_cannot_delete_bundled(tmp_path, sample_macro):
    bundled = tmp_path / "bundled"
    bundled.mkdir()
    p = MacroFileStore.save(sample_macro, bundled / "ex.ocmacro")
    lib = MacroLibrary(user_dir=tmp_path / "user", bundled_dir=bundled)
    with pytest.raises(MacroFileError):
        lib.delete(p)
    with pytest.raises(MacroFileError):
        lib.rename(p, "new")
    assert p.exists()


def test_sanitize_filename():
    assert sanitize_filename("a/b:c*d?") == "a_b_c_d_"
    assert sanitize_filename("   ") == "매크로"
    assert len(sanitize_filename("가" * 200)) == 80


# ------------------------------------------------------------------ 설정 저장
def test_settings_defaults_when_missing(tmp_path):
    store = SettingsStore(tmp_path / "no" / "settings.json")
    s = store.load()
    assert isinstance(s, AppSettings)
    assert s.theme == "dark"
    assert s.hotkeys.record_start == "f6"
    assert s.recording.record_mouse_move is True


def test_settings_save_and_load_roundtrip(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    s = AppSettings()
    s.theme = "light"
    s.default_save_dir = str(tmp_path / "macros")
    s.default_speed = 1.75
    s.confirm_before_run = False
    s.recording.move_interval_ms = 120
    s.recording.excluded_keys = ["capslock", "win"]
    s.hotkeys.play = "ctrl+f8"
    s.hotkeys.enabled = False
    s.recent_files = ["a.ocmacro", "b.ocmacro"]
    store.save(s)
    loaded = store.load()
    assert loaded.theme == "light"
    assert loaded.default_save_dir.endswith("macros")
    assert loaded.default_speed == 1.75
    assert loaded.confirm_before_run is False
    assert loaded.recording.move_interval_ms == 120
    assert loaded.recording.excluded_keys == ["capslock", "win"]
    assert loaded.hotkeys.play == "ctrl+f8"
    assert loaded.hotkeys.enabled is False
    assert loaded.recent_files == ["a.ocmacro", "b.ocmacro"]


def test_settings_corrupted_file_falls_back_to_defaults(tmp_path):
    p = tmp_path / "settings.json"
    p.write_text("{broken", encoding="utf-8")
    s = SettingsStore(p).load()
    assert s.theme == "dark"


def test_settings_clamps_bad_values():
    s = AppSettings.from_dict({
        "theme": "neon",
        "default_speed": 99,
        "recording": {"move_interval_ms": -100, "min_move_distance_px": "abc", "excluded_keys": "notalist"},
        "recent_files": "nope",
        "hotkeys": {"play": 123, "stop": "  ESC "},
    })
    assert s.theme == "dark"
    assert s.default_speed == 4.0
    assert s.recording.move_interval_ms == 0
    assert s.recording.min_move_distance_px == 5
    assert s.recording.excluded_keys == []
    assert s.recent_files == []
    assert s.hotkeys.play == "f8"
    assert s.hotkeys.stop == "esc"


def test_hotkey_settings_mapping_roundtrip():
    hk = HotkeySettings.from_dict({"record_start": "ctrl+f6", "play": "F9"})
    assert hk.record_start == "ctrl+f6"
    assert hk.play == "f9"
    assert hk.mapping()["emergency_stop"] == "esc"


def test_recording_options_roundtrip():
    r = RecordingOptions(record_mouse_move=False, move_interval_ms=75, clicks_only=True, excluded_keys=["Tab"])
    r2 = RecordingOptions.from_dict(r.to_dict())
    assert r2.record_mouse_move is False
    assert r2.move_interval_ms == 75
    assert r2.clicks_only is True
    assert r2.excluded_keys == ["tab"]
