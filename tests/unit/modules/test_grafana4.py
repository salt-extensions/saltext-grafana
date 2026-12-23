from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from salt.exceptions import CommandExecutionError

from saltext.grafana.modules import grafana4

profile = {"grafana_url": "http://grafana", "grafana_token": "token"}


def search_result(uid, slug, folder=None):
    result = {"uid": uid, "url": f"/d/{uid}/{slug}", "type": "dash-db"}
    if folder:
        result["folderTitle"] = folder
    return result


def mock_pages(*pages):
    """
    Mock ``requests.get`` returning the given search result pages in order.
    """
    responses = []
    for page in pages:
        response = MagicMock(status_code=200)
        response.json.return_value = page
        responses.append(response)
    return patch("requests.get", side_effect=responses)


def test_find_dashboard_uid_by_slug_and_by_uid():
    page = [search_result("uid1", "one"), search_result("uid2", "two")]
    with mock_pages(page):
        assert grafana4._find_dashboard_uid("two", profile) == "uid2"
    with mock_pages(page):
        assert grafana4._find_dashboard_uid("uid1", profile) == "uid1"


def test_find_dashboard_uid_returns_none_if_not_found():
    with mock_pages([search_result("uid1", "one")]):
        assert grafana4._find_dashboard_uid("missing", profile) is None


def test_find_dashboard_uid_prefers_uid_over_slug():
    # A dashboard whose slug equals the UID of another one
    page = [search_result("other", "uid2"), search_result("uid2", "two")]
    with mock_pages(page):
        assert grafana4._find_dashboard_uid("uid2", profile) == "uid2"


def test_find_dashboard_uid_raises_if_slug_is_ambiguous():
    page = [
        search_result("uid1", "same", folder="A"),
        search_result("uid2", "same", folder="B"),
    ]
    with mock_pages(page):
        with pytest.raises(CommandExecutionError, match="Multiple dashboards.*uid1.*uid2"):
            grafana4._find_dashboard_uid("same", profile)


def test_find_dashboard_uid_follows_pagination():
    with patch.object(grafana4, "_SEARCH_PAGE_SIZE", 2):
        pages = [
            [search_result("uid1", "one"), search_result("uid2", "two")],
            [search_result("uid3", "three")],
        ]
        with mock_pages(*pages) as rget:
            assert grafana4._find_dashboard_uid("three", profile) == "uid3"
    assert [call.kwargs["params"]["page"] for call in rget.call_args_list] == [1, 2]


def test_find_dashboard_uid_detects_ambiguity_across_pages():
    with patch.object(grafana4, "_SEARCH_PAGE_SIZE", 1):
        pages = [[search_result("uid1", "same")], [search_result("uid2", "same")], []]
        with mock_pages(*pages):
            with pytest.raises(CommandExecutionError, match="Multiple dashboards"):
                grafana4._find_dashboard_uid("same", profile)
