import pytest

from app.security import TokenError, create_token, decode_token, hash_password, verify_password


def test_password_roundtrip():
    h = hash_password("s3cret")
    assert h != "s3cret"
    assert verify_password("s3cret", h)


def test_wrong_password_fails():
    assert not verify_password("nope", hash_password("s3cret"))


def test_token_roundtrip():
    assert decode_token(create_token(42)) == 42


def test_expired_token_raises():
    with pytest.raises(TokenError):
        decode_token(create_token(42, expire_minutes=-1))


def test_tampered_token_raises():
    token = create_token(42)
    with pytest.raises(TokenError):
        decode_token(token[:-3] + ("aaa" if not token.endswith("aaa") else "bbb"))
