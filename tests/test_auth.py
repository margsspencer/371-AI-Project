import pytest

from gradplanner import auth


def test_accounts(tmp_path):
    db = tmp_path / "u.db"
    assert auth.create_account(" Jane@WFU.edu ", "longpassword", db) == "jane@wfu.edu"
    assert auth.sign_in("jane@wfu.edu", "longpassword", db) == "jane@wfu.edu"
    with pytest.raises(auth.AuthError):
        auth.create_account("jane@wfu.edu", "otherpassword", db)       # duplicate
    with pytest.raises(auth.AuthError):
        auth.sign_in("jane@wfu.edu", "wrong", db)
    with pytest.raises(auth.AuthError):
        auth.sign_in("nobody@wfu.edu", "longpassword", db)


@pytest.mark.parametrize("email", ["a@gmail.com", "a@wfu.edu.evil.com", "a@notwfu.edu", "wfu.edu", ""])
def test_rejects_non_wfu_email(email, tmp_path):
    with pytest.raises(auth.AuthError):
        auth.create_account(email, "longpassword", tmp_path / "u.db")


def test_accepts_wfu_subdomain(tmp_path):
    assert auth.create_account("a@demon.wfu.edu", "longpassword", tmp_path / "u.db") == "a@demon.wfu.edu"


def test_short_password_and_lockout(tmp_path):
    db = tmp_path / "u.db"
    with pytest.raises(auth.AuthError):
        auth.create_account("a@wfu.edu", "short", db)
    auth.create_account("a@wfu.edu", "longpassword", db)
    for _ in range(auth.MAX_FAILS):
        with pytest.raises(auth.AuthError):
            auth.sign_in("a@wfu.edu", "bad", db)
    with pytest.raises(auth.AuthError, match="Too many"):
        auth.sign_in("a@wfu.edu", "longpassword", db)


def test_saved_profile_roundtrip(tmp_path):
    db = tmp_path / "u.db"
    auth.create_account("a@wfu.edu", "longpassword", db)
    assert auth.load_saved_profile("a@wfu.edu", db) is None
    auth.save_profile("a@wfu.edu", {"name": "A", "majors": ["CSC-BS"]}, db)
    assert auth.load_saved_profile("a@wfu.edu", db) == {"name": "A", "majors": ["CSC-BS"]}


def test_stay_signed_in_sessions(tmp_path):
    db = tmp_path / "u.db"
    auth.create_account("a@wfu.edu", "longpassword", db)
    token = auth.create_session("a@wfu.edu", db)
    assert auth.user_for_token(token, db) == "a@wfu.edu"
    assert auth.user_for_token("not-a-token", db) is None and auth.user_for_token(None, db) is None
    auth.end_session(token, db)
    assert auth.user_for_token(token, db) is None


def test_expired_session(tmp_path, monkeypatch):
    db = tmp_path / "u.db"
    token = auth.create_session("a@wfu.edu", db)
    monkeypatch.setattr(auth.time, "time", lambda: 9e12)
    assert auth.user_for_token(token, db) is None
