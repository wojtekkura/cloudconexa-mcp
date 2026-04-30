from __future__ import annotations

import pytest

from cloudconnexa_mcp.client import CloudConnexaClient, ReadOnlyViolation


def test_query_passes() -> None:
    CloudConnexaClient._assert_read_only("query { hosts { id } }")


def test_unnamed_query_passes() -> None:
    CloudConnexaClient._assert_read_only("{ hosts { id } }")


def test_mutation_blocked() -> None:
    with pytest.raises(ReadOnlyViolation):
        CloudConnexaClient._assert_read_only("mutation { deleteHost(id: 1) { ok } }")


def test_subscription_blocked() -> None:
    with pytest.raises(ReadOnlyViolation):
        CloudConnexaClient._assert_read_only("subscription { events { id } }")


def test_invalid_query_blocked() -> None:
    with pytest.raises(ReadOnlyViolation):
        CloudConnexaClient._assert_read_only("not graphql at all")
