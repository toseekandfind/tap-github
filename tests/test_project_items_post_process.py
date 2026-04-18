"""Unit tests for ProjectItemsStream.post_process id coercion.

Regression tests for https://github.com/MeltanoLabs/tap-github/issues/514 —
GraphQL's ``databaseId`` is returned as an integer, but the stream schema
declares ``id`` as a string. Coercion happens in
``ProjectItemsStream.post_process``.
"""

from __future__ import annotations

import datetime
from unittest.mock import patch

import pytest

from tap_github.organization_streams import ProjectItemsStream
from tap_github.tap import TapGitHub


@pytest.fixture
def stream() -> ProjectItemsStream:
    """Build a ProjectItemsStream instance suitable for post_process tests."""
    config = {
        "metrics_log_level": "warning",
        "start_date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"),
        "organizations": ["MeltanoLabs"],
        "rate_limit_buffer": 100,
    }
    with patch("tap_github.client.GitHubGraphqlStream.authenticator"):
        tap = TapGitHub(config=config)
    s = ProjectItemsStream(tap=tap)
    # Declare a single "Title" text field so post_process pops and processes it.
    s._current_project_field_configurations = [
        {"name": "Title", "dataType": "TITLE"},
    ]
    return s


def _title_alias(stream: ProjectItemsStream) -> str:
    return stream._generate_gql_alias("Title")


def test_post_process_coerces_title_id_to_string(stream: ProjectItemsStream) -> None:
    """The databaseId of a field value must be stringified (issue #514)."""
    alias = _title_alias(stream)
    row = {
        "node_id": "PVTI_123",
        "id": 987654321,  # fullDatabaseId, Int in GraphQL response
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-02T00:00:00Z",
        "is_archived": False,
        "type": "ISSUE",
        "creator": None,
        "content": None,
        alias: {
            "__typename": "ProjectV2ItemFieldTextValue",
            "node_id": "PVTFV_456",
            "id": 455704776,  # databaseId, Int in GraphQL response
            "text": "My item title",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-02T00:00:00Z",
            "creator": None,
        },
    }
    context = {"org": "MeltanoLabs", "project_number": 1}

    processed = stream.post_process(row, context)

    assert processed["title"] is not None
    assert processed["title"]["id"] == "455704776"
    assert isinstance(processed["title"]["id"], str)
    # node_id must remain an opaque string, unchanged
    assert processed["title"]["node_id"] == "PVTFV_456"
    # The outer record's id (fullDatabaseId) is also coerced
    assert processed["id"] == "987654321"


def test_post_process_coerces_creator_id(stream: ProjectItemsStream) -> None:
    """The creator.id (databaseId via ACTOR_FRAGMENT) must also be stringified."""
    alias = _title_alias(stream)
    row = {
        "node_id": "PVTI_123",
        "id": "987654321",
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-02T00:00:00Z",
        "is_archived": False,
        "type": "ISSUE",
        "creator": {
            "login": "octocat",
            "type": "User",
            "node_id": "U_1",
            "id": 583231,  # Int in GraphQL response
        },
        "content": None,
        alias: {
            "__typename": "ProjectV2ItemFieldTextValue",
            "node_id": "PVTFV_456",
            "id": 1,
            "text": "t",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-02T00:00:00Z",
            "creator": {
                "login": "octocat",
                "type": "User",
                "node_id": "U_1",
                "id": 583231,
            },
        },
    }
    context = {"org": "MeltanoLabs", "project_number": 1}

    processed = stream.post_process(row, context)

    assert processed["creator"]["id"] == "583231"
    assert processed["title"]["creator"]["id"] == "583231"
    # Non-id fields on creator are passed through untouched.
    assert processed["creator"]["login"] == "octocat"


def test_post_process_handles_null_ids(stream: ProjectItemsStream) -> None:
    """Null databaseId (nullable in GraphQL) must stay None, not 'None'."""
    alias = _title_alias(stream)
    row = {
        "node_id": "PVTI_123",
        "id": None,
        "created_at": "2024-01-01T00:00:00Z",
        "updated_at": "2024-01-02T00:00:00Z",
        "is_archived": False,
        "type": "ISSUE",
        "creator": {"login": "octocat", "type": "User", "node_id": "U_1", "id": None},
        "content": None,
        alias: {
            "__typename": "ProjectV2ItemFieldTextValue",
            "node_id": "PVTFV_456",
            "id": None,
            "text": "t",
            "created_at": "2024-01-01T00:00:00Z",
            "updated_at": "2024-01-02T00:00:00Z",
            "creator": None,
        },
    }
    context = {"org": "MeltanoLabs", "project_number": 1}

    processed = stream.post_process(row, context)

    assert processed["id"] is None
    assert processed["creator"]["id"] is None
    assert processed["title"]["id"] is None
