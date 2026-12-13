import pytest

from doktorvater.engine import load_content


@pytest.fixture(scope="session")
def content():
    return load_content()
