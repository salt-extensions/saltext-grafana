"""
Functional tests for the ``grafana4`` execution module, run against a real
Grafana instance in a container (see ``conftest.py``).
"""

# Many fixtures (e.g. ``org``) are requested for their setup/teardown side effects only.
# pylint: disable=unused-argument

import pytest
import requests
from salt.exceptions import CommandExecutionError
from saltfactories.utils import random_string

pytestmark = [
    pytest.mark.skip_on_windows,
    pytest.mark.slow_test,
]


@pytest.fixture
def username():
    return random_string("user-").lower()


@pytest.fixture
def user(grafana4, profile, username):
    grafana4.create_user(
        profile=profile,
        name="Test User",
        email=f"{username}@example.com",
        login=username,
        password="Sup3r-secret!",
    )
    created = grafana4.get_user(username, profile=profile)
    try:
        yield created
    finally:
        grafana4.delete_user(created["id"], profile=profile)


@pytest.fixture
def orgname():
    return random_string("org-")


@pytest.fixture
def org(grafana4, profile, orgname):
    grafana4.create_org(profile=profile, name=orgname)
    created = grafana4.get_org(orgname, profile=profile)
    try:
        yield created
    finally:
        # Grafana refuses to delete the active org of the API user
        # (orgname arguments switch it as a side effect).
        grafana4.switch_org("Main Org.", profile=profile)
        grafana4.delete_org(created["id"], profile=profile)


@pytest.fixture
def datasource_name():
    return random_string("ds-")


@pytest.fixture
def datasource(grafana4, profile, org, orgname, datasource_name):
    grafana4.create_datasource(
        orgname,
        profile=profile,
        name=datasource_name,
        type="prometheus",
        url="http://prometheus.invalid:9090",
        access="proxy",
    )
    return grafana4.get_datasource(datasource_name, orgname, profile=profile)


def test_grafana_is_reachable(grafana_version):
    assert grafana_version


# Users


def test_get_users_contains_admin(grafana4, profile):
    logins = [u["login"] for u in grafana4.get_users(profile=profile)]
    assert "admin" in logins


def test_create_and_get_user(grafana4, profile, user, username):
    assert user["login"] == username
    assert user["name"] == "Test User"
    assert user["email"] == f"{username}@example.com"


def test_get_user_data(grafana4, profile, user, username):
    data = grafana4.get_user_data(user["id"], profile=profile)
    assert data["login"] == username


def test_update_user(grafana4, profile, user, username):
    ret = grafana4.update_user(
        user["id"],
        profile=profile,
        name="Renamed",
        email=f"{username}@example.org",
        login=username,
    )
    assert ret["message"] == "User updated"
    updated = grafana4.get_user_data(user["id"], profile=profile)
    assert updated["name"] == "Renamed"
    assert updated["email"] == f"{username}@example.org"


def test_update_user_password(grafana4, profile, user):
    ret = grafana4.update_user_password(user["id"], profile=profile, password="N3w-secret!")
    assert ret["message"] == "User password updated"


def test_update_user_permissions(grafana4, profile, user):
    ret = grafana4.update_user_permissions(user["id"], profile=profile, isGrafanaAdmin=True)
    assert ret["message"] == "User permissions updated"
    assert grafana4.get_user_data(user["id"], profile=profile)["isGrafanaAdmin"] is True


def test_get_user_orgs(grafana4, profile, user):
    orgs = grafana4.get_user_orgs(user["id"], profile=profile)
    assert "Main Org." in [o["name"] for o in orgs]


def test_get_user_returns_none_for_unknown_login(grafana4, profile):
    assert grafana4.get_user(random_string("nope-"), profile=profile) is None


def test_delete_user(grafana4, profile, username):
    grafana4.create_user(
        profile=profile,
        name="Short lived",
        email=f"{username}@example.com",
        login=username,
        password="Sup3r-secret!",
    )
    created = grafana4.get_user(username, profile=profile)
    ret = grafana4.delete_user(created["id"], profile=profile)
    assert ret["message"] == "User deleted"
    assert grafana4.get_user(username, profile=profile) is None


# Organizations


def test_get_orgs_contains_main_org(grafana4, profile):
    assert "Main Org." in [o["name"] for o in grafana4.get_orgs(profile=profile)]


def test_create_and_get_org(grafana4, profile, org, orgname):
    assert org["name"] == orgname
    assert orgname in [o["name"] for o in grafana4.get_orgs(profile=profile)]


def test_update_org(grafana4, profile, org, orgname):
    new_name = f"{orgname}-renamed"
    ret = grafana4.update_org(org["id"], profile=profile, name=new_name)
    assert ret["message"] == "Organization updated"
    assert grafana4.get_org(new_name, profile=profile)["id"] == org["id"]


def test_delete_org(grafana4, profile, orgname):
    grafana4.create_org(profile=profile, name=orgname)
    created = grafana4.get_org(orgname, profile=profile)
    ret = grafana4.delete_org(created["id"], profile=profile)
    assert ret["message"] == "Organization deleted"
    assert orgname not in [o["name"] for o in grafana4.get_orgs(profile=profile)]


def test_switch_org(grafana4, profile, org, orgname):
    ret = grafana4.switch_org(orgname, profile=profile)
    assert ret["name"] == orgname
    grafana4.switch_org("Main Org.", profile=profile)


def test_org_prefs(grafana4, profile, org, orgname):
    ret = grafana4.update_org_prefs(orgname, profile=profile, theme="dark")
    assert ret["message"] == "Preferences updated"
    assert grafana4.get_org_prefs(orgname, profile=profile)["theme"] == "dark"


def test_update_org_address(grafana4, profile, org, orgname):
    ret = grafana4.update_org_address(orgname, profile=profile, city="Palo Alto")
    assert ret["message"] == "Address updated"
    assert grafana4.get_org(orgname, profile=profile)["address"]["city"] == "Palo Alto"


def test_get_org_address(grafana4, profile, org, orgname):
    grafana4.update_org_address(orgname, profile=profile, city="Palo Alto")
    assert grafana4.get_org_address(orgname, profile=profile)["city"] == "Palo Alto"


# Organization users


def test_org_user_lifecycle(grafana4, profile, org, orgname, user, username):
    ret = grafana4.create_org_user(orgname, profile=profile, loginOrEmail=username, role="Viewer")
    assert ret["message"] == "User added to organization"
    users = {u["login"]: u for u in grafana4.get_org_users(orgname, profile=profile)}
    assert users[username]["role"] == "Viewer"

    ret = grafana4.update_org_user(user["id"], orgname, profile=profile, role="Editor")
    assert ret["message"] == "Organization user updated"
    users = {u["login"]: u for u in grafana4.get_org_users(orgname, profile=profile)}
    assert users[username]["role"] == "Editor"

    ret = grafana4.delete_org_user(user["id"], orgname, profile=profile)
    assert ret["message"] == "User removed from organization"
    users = [u["login"] for u in grafana4.get_org_users(orgname, profile=profile)]
    assert username not in users


def test_delete_user_org(grafana4, profile, org, orgname, user, username):
    grafana4.create_org_user(orgname, profile=profile, loginOrEmail=username, role="Viewer")
    ret = grafana4.delete_user_org(user["id"], org["id"], profile=profile)
    assert ret["message"] == "User removed from organization"
    assert orgname not in [o["name"] for o in grafana4.get_user_orgs(user["id"], profile=profile)]


# Data sources


def test_create_and_get_datasource(grafana4, profile, datasource, orgname, datasource_name):
    assert datasource["name"] == datasource_name
    assert datasource["type"] == "prometheus"
    names = [d["name"] for d in grafana4.get_datasources(orgname, profile=profile)]
    assert datasource_name in names


def test_get_datasource_returns_none_for_unknown_name(grafana4, profile, org, orgname):
    assert grafana4.get_datasource(random_string("nope-"), orgname, profile=profile) is None


def test_update_datasource(grafana4, profile, datasource, orgname, datasource_name):
    grafana4.switch_org(orgname, profile=profile)
    grafana4.update_datasource(
        datasource["id"],
        profile=profile,
        name=datasource_name,
        type="prometheus",
        url="http://other.invalid:9091",
        access="proxy",
    )
    updated = grafana4.get_datasource(datasource_name, orgname, profile=profile)
    assert updated["url"] == "http://other.invalid:9091"


def test_delete_datasource(grafana4, profile, datasource, orgname, datasource_name):
    grafana4.switch_org(orgname, profile=profile)
    grafana4.delete_datasource(datasource["id"], profile=profile)
    assert grafana4.get_datasource(datasource_name, orgname, profile=profile) is None


def test_update_and_delete_datasource_with_unknown_id_raise(grafana4, profile, org, orgname):
    grafana4.switch_org(orgname, profile=profile)
    with pytest.raises(CommandExecutionError, match="not found"):
        grafana4.update_datasource(999999, profile=profile, name="x", type="prometheus")
    with pytest.raises(CommandExecutionError, match="not found"):
        grafana4.delete_datasource(999999, profile=profile)


# Dashboards


@pytest.fixture
def dashboard_title():
    return random_string("Dash ")


@pytest.fixture
def dashboard(grafana4, profile, org, orgname, dashboard_title):
    ret = grafana4.create_update_dashboard(
        orgname,
        profile=profile,
        dashboard={"title": dashboard_title, "panels": []},
        overwrite=True,
    )
    return ret


def test_create_update_dashboard(grafana4, profile, dashboard):
    assert dashboard["status"] == "success"
    assert dashboard["uid"]
    assert dashboard["slug"]


def test_create_update_dashboard_overwrites(grafana4, profile, orgname, dashboard, dashboard_title):
    again = grafana4.create_update_dashboard(
        orgname,
        profile=profile,
        # Grafana only bumps the version when the content changed
        dashboard={
            "title": dashboard_title,
            "uid": dashboard["uid"],
            "tags": ["updated"],
            "panels": [],
        },
        overwrite=True,
    )
    assert again["uid"] == dashboard["uid"]
    assert again["version"] == dashboard["version"] + 1


def test_get_dashboard(grafana4, profile, orgname, dashboard, dashboard_title):
    result = grafana4.get_dashboard(dashboard["slug"], orgname, profile=profile)
    assert result is not None
    assert result["title"] == dashboard_title


def test_get_dashboard_by_uid(grafana4, profile, orgname, dashboard, dashboard_title):
    result = grafana4.get_dashboard(dashboard["uid"], orgname, profile=profile)
    assert result["title"] == dashboard_title


def test_get_dashboard_returns_none_for_unknown_dashboard(grafana4, profile, org, orgname):
    assert grafana4.get_dashboard(random_string("nope-"), orgname, profile=profile) is None


def test_delete_dashboard(grafana4, profile, orgname, dashboard):
    grafana4.delete_dashboard(dashboard["slug"], orgname, profile=profile)
    assert grafana4.get_dashboard(dashboard["slug"], orgname, profile=profile) is None


def test_delete_dashboard_raises_for_unknown_dashboard(grafana4, profile, org, orgname):
    with pytest.raises(CommandExecutionError, match="not found"):
        grafana4.delete_dashboard(random_string("nope-"), orgname, profile=profile)


def test_dashboards_with_the_same_slug_in_different_folders(
    grafana4, profile, org, orgname, dashboard_title
):
    """
    Slugs are not unique across folders: refuse to guess, but the UID always works.
    """
    grafana4.switch_org(orgname, profile=profile)
    created = []
    for _ in range(2):
        folder = requests.post(
            f"{profile['grafana_url']}/api/folders",
            json={"title": random_string("folder-")},
            auth=(profile["grafana_user"], profile["grafana_password"]),
            timeout=15,
        ).json()
        created.append(
            grafana4.create_update_dashboard(
                profile=profile,
                dashboard={"title": dashboard_title, "panels": []},
                folderUid=folder["uid"],
            )
        )
    slug = created[0]["slug"]
    assert created[1]["slug"] == slug

    with pytest.raises(CommandExecutionError, match="Multiple dashboards"):
        grafana4.get_dashboard(slug, profile=profile)
    with pytest.raises(CommandExecutionError, match="Multiple dashboards"):
        grafana4.delete_dashboard(slug, profile=profile)

    # Nothing was deleted by the failed attempt, the UID is unambiguous
    assert grafana4.get_dashboard(created[0]["uid"], profile=profile)["title"] == dashboard_title
    grafana4.delete_dashboard(created[0]["uid"], profile=profile)
    assert grafana4.get_dashboard(created[0]["uid"], profile=profile) is None
    assert grafana4.get_dashboard(created[1]["uid"], profile=profile) is not None
    # With only one dashboard left, the slug is unambiguous again
    assert grafana4.get_dashboard(slug, profile=profile)["uid"] == created[1]["uid"]
