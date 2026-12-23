"""
Fixtures for functional tests that need a real Grafana instance.

A Grafana container is started once per test package. The tests are skipped
when ``docker`` is not installed or the Docker daemon is not reachable
(e.g. on the Windows/macOS CI runners).

Set ``GRAFANA_IMAGE`` to test against a different image, e.g.
``GRAFANA_IMAGE=grafana/grafana:latest``.
"""

import os
import time

import pytest
import requests
from saltfactories.utils import random_string

# Pinned, so a new Grafana release cannot break CI unannounced.
# Bump it deliberately (or override with GRAFANA_IMAGE) to test newer versions.
GRAFANA_IMAGE = os.environ.get("GRAFANA_IMAGE", "grafana/grafana:13.4.1")
GRAFANA_PORT = 3000
GRAFANA_USER = "admin"
GRAFANA_PASSWORD = "admin"  # nosec B105 - throwaway test container


def _wait_for_grafana(timeout_at, url):  # pragma: no cover
    while time.time() <= timeout_at:
        try:
            if requests.get(f"{url}/api/health", timeout=3).status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(1)
    return False


@pytest.fixture(scope="package")
def grafana_container(salt_factories):
    pytest.importorskip("docker")
    container = salt_factories.get_container(
        random_string("grafana-"),
        GRAFANA_IMAGE,
        pull_before_start=True,
        skip_on_pull_failure=True,
        skip_if_docker_client_not_connectable=True,
        container_run_kwargs={"ports": {f"{GRAFANA_PORT}/tcp": None}},
        # None: check the random host port Docker maps to the container port
        check_ports={GRAFANA_PORT: None},
        start_timeout=120,
    )
    with container.started() as factory:
        url = f"http://127.0.0.1:{factory.get_host_port_binding(GRAFANA_PORT)}"
        # Grafana answers a few seconds after the port opens: wait until it is healthy.
        if not _wait_for_grafana(time.time() + 120, url):
            pytest.fail(f"Grafana at {url} did not become healthy")
        factory.url = url
        yield factory


@pytest.fixture(scope="package")
def profile(grafana_container):
    """
    Grafana profile (as a dict) pointing at the test container.
    """
    return {
        "grafana_url": grafana_container.url,
        "grafana_user": GRAFANA_USER,
        "grafana_password": GRAFANA_PASSWORD,
        "grafana_timeout": 15,
    }


@pytest.fixture(scope="package")
def grafana_version(profile):
    return requests.get(f"{profile['grafana_url']}/api/health", timeout=10).json()["version"]


@pytest.fixture
def grafana4(modules):
    return modules.grafana4
