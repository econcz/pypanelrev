import sys

import pytest

import panelrev  # noqa: F401  (loads the module panelrev.panelrev)


@pytest.fixture(autouse=True)
def _fresh_session_for_doctests(request):
    # the docstring examples show the output of a new session, in which
    # panelrev() prints its message on lags and leads once
    if type(request.node).__name__ == "DoctestItem":
        sys.modules["panelrev.panelrev"]._LEAD_MESSAGE_SHOWN = False
    yield
