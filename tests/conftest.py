import logging
import os
import time

import pytest
import requests
from pytestshellutils.utils import ports
from saltfactories.utils import random_string

from saltext.grafana import PACKAGE_ROOT

# CI pins the tag in .github/workflows/test-action.yml (updated by Renovate).
# Local runs default to the latest release, set GRAFANA_TAG to override.
# GRAFANA_IMAGE selects a different image name, e.g. grafana/grafana-enterprise.
GRAFANA_IMAGE = "{}:{}".format(  # pylint: disable=consider-using-f-string
    os.environ.get("GRAFANA_IMAGE", "grafana/grafana"),
    os.environ.get("GRAFANA_TAG", "latest"),
)

# Reset the root logger to its default level(because salt changed it)
logging.root.setLevel(logging.WARNING)


# This swallows all logging to stdout.
# To show select logs, set --log-cli-level=<level>
for handler in logging.root.handlers[:]:  # pragma: no cover
    logging.root.removeHandler(handler)
    handler.close()


@pytest.fixture(scope="session")
def salt_factories_config():  # pragma: no cover
    """
    Return a dictionary with the keyword arguments for FactoriesManager
    """
    return {
        "code_dir": str(PACKAGE_ROOT),
        "inject_sitecustomize": "COVERAGE_PROCESS_START" in os.environ,
        "start_timeout": 120 if os.environ.get("CI") else 60,
    }


@pytest.fixture(scope="package")
def master_config():  # pragma: no cover
    """
    Salt master configuration overrides for integration tests.
    """
    return {}


@pytest.fixture(scope="package")
def master(salt_factories, master_config):  # pragma: no cover
    return salt_factories.salt_master_daemon(random_string("master-"), overrides=master_config)


@pytest.fixture(scope="package")
def minion_config():  # pragma: no cover
    """
    Salt minion configuration overrides for integration tests.
    """
    return {}


@pytest.fixture(scope="package")
def minion(master, minion_config):  # pragma: no cover
    return master.salt_minion_daemon(random_string("minion-"), overrides=minion_config)


@pytest.fixture(scope="session")
def grafana_port():
    return ports.get_unused_localhost_port()


@pytest.fixture(scope="session")
def grafana_password():
    return random_string("grafana-")


def _grafana_healthy(timeout_at, url):  # pragma: no cover
    # Grafana answers a few seconds after the port opens: wait until it is healthy.
    while time.time() <= timeout_at:
        try:
            if requests.get(f"{url}/api/health", timeout=3).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(1)
    return False


@pytest.fixture(scope="session")
def container(salt_factories, grafana_port, grafana_password):
    """
    A Grafana container, started once per test run. Tests requiring it are
    skipped when ``docker`` is not installed or the Docker daemon is not
    reachable (e.g. on the Windows/macOS CI runners).
    """
    pytest.importorskip("docker")
    container = salt_factories.get_container(
        random_string("grafana-"),
        GRAFANA_IMAGE,
        pull_before_start=True,
        skip_on_pull_failure=True,
        skip_if_docker_client_not_connectable=True,
        container_run_kwargs={
            "ports": {"3000/tcp": grafana_port},
            "environment": {"GF_SECURITY_ADMIN_PASSWORD": grafana_password},
        },
        start_timeout=120,
    )
    container.container_start_check(_grafana_healthy, f"http://127.0.0.1:{grafana_port}")
    with container.started() as factory:
        yield factory


@pytest.fixture(scope="session")
def profile(container, grafana_port, grafana_password):  # pylint: disable=unused-argument
    """
    Grafana profile (as a dict) pointing at the test container.
    """
    return {
        "grafana_url": f"http://127.0.0.1:{grafana_port}",
        "grafana_user": "admin",
        "grafana_password": grafana_password,
        "grafana_timeout": 15,
    }


@pytest.fixture(scope="session")
def grafana_version(profile):
    return requests.get(f"{profile['grafana_url']}/api/health", timeout=10).json()["version"]
