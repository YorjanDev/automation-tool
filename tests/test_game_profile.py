from profiles.game_profile import Action, GameProfile


def test_load_missing_file_starts_empty(tmp_path):
    profile = GameProfile(str(tmp_path / "actions.json"))
    profile.load()
    assert profile.actions == []


def test_load_corrupt_json_starts_empty(tmp_path):
    path = tmp_path / "actions.json"
    path.write_text("{corrupt", encoding="utf-8")
    profile = GameProfile(str(path))
    profile.load()
    assert profile.actions == []


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "actions.json"
    profile = GameProfile(str(path), name="farm")
    a1 = GameProfile.new_action("templates/a.png", "click_left", profile="farm")
    a2 = GameProfile.new_action("templates/b.png", "keypress", key="ctrl+1", profile="other")
    profile.add_action(a1)
    profile.add_action(a2)
    profile.save()

    loaded = GameProfile(str(path), name="farm")
    loaded.load()
    assert len(loaded.actions) == 2
    assert [a.id for a in loaded.actions_for("farm")] == [a1.id]
    assert [a.id for a in loaded.actions_for("other")] == [a2.id]
    assert len(loaded.actions_for(None)) == 2


def test_remove_action(tmp_path):
    profile = GameProfile(str(tmp_path / "actions.json"))
    a1 = Action(id="1", template="t.png", action_type="click_left")
    profile.add_action(a1)
    assert profile.remove_action("1") is True
    assert profile.remove_action("1") is False
    assert profile.actions == []
