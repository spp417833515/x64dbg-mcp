from agent.logic.decode import contains_text, hexdump, printable_strings


def test_contains_text_utf8():
    assert contains_text(b"GET /generate_204 HTTP/1.1", "generate_204")


def test_contains_text_utf16():
    assert contains_text("Host".encode("utf-16-le"), "Host")


def test_contains_text_absent():
    assert not contains_text(b"abc", "xyz")


def test_contains_text_empty_needle():
    assert not contains_text(b"abc", "")


def test_hexdump_basic():
    d = hexdump(b"AB")
    assert "41 42" in d and "AB" in d


def test_hexdump_truncates():
    assert "+1 bytes" in hexdump(b"x" * 257, max_bytes=256)


def test_printable_strings():
    assert "HTTP" in printable_strings(b"\x00\x01HTTP\x00")
