from app.core.security import create_access_token, decode_access_token, decrypt_token, encrypt_token


def test_encrypt_decrypt_round_trip() -> None:
    raw = "sample-token"
    enc = encrypt_token(raw)
    assert enc != raw
    assert decrypt_token(enc) == raw


def test_jwt_round_trip() -> None:
    token = create_access_token("abc123")
    payload = decode_access_token(token)
    assert payload["sub"] == "abc123"
