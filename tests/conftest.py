import logging
import os
import time
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import pytest
import requests

from tests.constants import (
    BASE_URL,
    HTTP_ACCEPTED,
    HTTP_CREATED,
    HTTP_NOT_FOUND,
    HTTP_NO_CONTENT,
    HTTP_OK,
    REQUEST_TIMEOUT,
)


logger = logging.getLogger(__name__)


def pytest_configure(config):
    logs_dir = Path("logs")
    logs_dir.mkdir(exist_ok=True)
    config.test_results_file = logs_dir / f"test-results-{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.log"


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    lines = ["TEST RESULTS", ""]
    total = 0

    for status, title in (("passed", "PASSED"), ("failed", "FAILED"), ("skipped", "SKIPPED"), ("error", "ERROR")):
        reports = terminalreporter.stats.get(status, [])
        total += len(reports)
        if not reports:
            continue

        lines.append(title)
        for report in reports:
            lines.append(f"- {report.nodeid}")
        lines.append("")

    lines.append(f"TOTAL: {total}")
    lines.append(f"EXIT CODE: {exitstatus}")

    config.test_results_file.write_text("\n".join(lines), encoding="utf-8")


@pytest.fixture(scope="session")
def token():
    value = os.getenv("YANDEX_DISK_TOKEN")
    if not value:
        pytest.skip("YANDEX_DISK_TOKEN is required")
    return value


@pytest.fixture
def headers(token):
    return {"Authorization": f"OAuth {token}"}


@pytest.fixture
def api_request():
    session = requests.Session()

    def request(method, url, **kwargs):
        kwargs.setdefault("timeout", REQUEST_TIMEOUT)
        params = kwargs.get("params")
        logger.debug("HTTP %s %s params=%s timeout=%s", method, url, params, kwargs["timeout"])
        response = session.request(method, url, **kwargs)
        logger.debug("HTTP %s %s -> %s", method, response.url, response.status_code)
        if response.status_code >= 400:
            logger.info("Error response body: %s", response.text)
        return response

    yield request
    session.close()


@pytest.fixture
def test_dir(api_request, headers):
    path = f"disk:/pytest-yandex-disk-{uuid4().hex}"
    logger.info("Creating test directory: %s", path)
    response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": path})
    assert response.status_code == HTTP_CREATED, response.text
    logger.info("Test directory created: %s", path)

    yield path

    try:
        logger.info("Cleaning up test directory: %s", path)
        response = api_request(
            "DELETE",
            f"{BASE_URL}/resources",
            headers=headers,
            params={"path": path, "permanently": "true"},
        )
        if response.status_code not in (HTTP_ACCEPTED, HTTP_NO_CONTENT, HTTP_NOT_FOUND):
            print(f"Cleanup failed for {path}: {response.status_code} {response.text}")
        else:
            logger.info("Cleanup finished for test directory: %s", path)
    except requests.RequestException as error:
        print(f"Cleanup request failed for {path}: {error}")


@pytest.fixture
def wait_resource(api_request):
    def wait(headers, path, expected_status, attempts=10):
        response = None
        logger.info("Waiting for resource %s to return status %s", path, expected_status)
        for _ in range(attempts):
            response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": path})
            if response.status_code == expected_status:
                logger.info("Resource %s reached status %s", path, expected_status)
                return response
            time.sleep(0.5)
        actual_status = response.status_code if response is not None else "no response"
        actual_body = response.text if response is not None else ""
        pytest.fail(
            f"Resource {path} did not reach status {expected_status}. "
            f"Last status: {actual_status}. Last body: {actual_body}"
        )

    return wait


@pytest.fixture
def wait_file_size(api_request):
    def wait(headers, path, expected_size, attempts=10):
        response = None
        logger.info("Waiting for file %s to have size %s", path, expected_size)
        for _ in range(attempts):
            response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": path})
            if response.status_code == HTTP_OK and response.json().get("size") == expected_size:
                logger.info("File %s reached expected size %s", path, expected_size)
                return response
            time.sleep(0.5)
        actual_size = response.json().get("size") if response is not None and response.status_code == HTTP_OK else None
        pytest.fail(f"File {path} did not reach size {expected_size}. Last size: {actual_size}")

    return wait


@pytest.fixture
def upload_file(api_request, wait_resource):
    def upload(headers, path, data, overwrite=True):
        logger.info("Uploading file: %s", path)
        upload_link = api_request(
            "GET",
            f"{BASE_URL}/resources/upload",
            headers=headers,
            params={"path": path, "overwrite": str(overwrite).lower()},
        )
        assert upload_link.status_code == HTTP_OK, upload_link.text

        upload_response = api_request("PUT", upload_link.json()["href"], data=data)
        assert upload_response.status_code in (HTTP_CREATED, HTTP_ACCEPTED), upload_response.text
        return wait_resource(headers, path, HTTP_OK)

    return upload


