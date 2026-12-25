from app import add


def test_flow():
    assert str(add(int("20"), int("22"))) == "42"
