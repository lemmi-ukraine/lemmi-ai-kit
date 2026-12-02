"""Sample tests of the ledger repository, kept as fixture data.

The kit's own suite must never collect this file, so its one test fails wherever it runs.
"""

import json

import pytest


@pytest.fixture
def entry():
    return {"amount": 5}


def test_a_posted_entry_keeps_its_amount(entry):
    assert entry["amount"] == 7, "the kit's suite ran a fixture's sample test"
