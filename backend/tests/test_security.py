from app.infra.security import SessionTokens, constant_time_equals, short_hash

SECRET = "x" * 32


def test_issue_and_verify_roundtrip():
    tokens = SessionTokens(SECRET, ttl_seconds=60, clock=lambda: 1_000)
    token, claims = tokens.issue()
    verified = tokens.verify(token)
    assert verified == claims
    assert verified.expires_at == 1_060


def test_expired_token_is_rejected():
    now = [1_000]
    tokens = SessionTokens(SECRET, ttl_seconds=60, clock=lambda: now[0])
    token, _ = tokens.issue()
    now[0] = 1_061
    assert tokens.verify(token) is None


def test_tampered_token_is_rejected():
    tokens = SessionTokens(SECRET, ttl_seconds=60)
    token, _ = tokens.issue()
    version, sid, exp, sig = token.split(".")
    assert tokens.verify(f"{version}.{sid}.{int(exp) + 99999}.{sig}") is None
    assert tokens.verify(f"{version}.other-session.{exp}.{sig}") is None
    assert tokens.verify(token[:-2] + "xx") is None


def test_token_from_another_secret_is_rejected():
    token, _ = SessionTokens(SECRET).issue()
    assert SessionTokens("y" * 32).verify(token) is None


def test_garbage_is_rejected():
    tokens = SessionTokens(SECRET)
    for bad in (None, "", "abc", "v1.a.b", "v2.a.1.c", "v1.a.notanumber.c", "x" * 1000):
        assert tokens.verify(bad) is None


def test_short_secret_is_refused():
    try:
        SessionTokens("short")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_helpers():
    assert constant_time_equals("abc", "abc")
    assert not constant_time_equals("abc", "abd")
    assert short_hash("a") == short_hash("a") != short_hash("b")
    assert len(short_hash("a")) == 10
