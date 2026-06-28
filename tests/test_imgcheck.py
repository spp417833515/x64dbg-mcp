from agent.logic.imgcheck import is_blank


def test_blank_all_zero():
    assert is_blank(bytes(3000))


def test_not_blank_varied():
    assert not is_blank(bytes(range(256)) * 12)


def test_empty_is_blank():
    assert is_blank(b"")
