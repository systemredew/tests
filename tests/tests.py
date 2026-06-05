import logging

import pytest

from tests.constants import (
    BASE_URL,
    HTTP_ACCEPTED,
    HTTP_BAD_REQUEST,
    HTTP_CONFLICT,
    HTTP_CREATED,
    HTTP_NO_CONTENT,
    HTTP_NOT_FOUND,
    HTTP_OK,
    HTTP_UNAUTHORIZED,
)
from tests.logger import assert_error_response


logger = logging.getLogger(__name__)


# Auth


@pytest.mark.negative
def test_request_without_token_returns_401(api_request):
    logger.info("Requesting disk info without token")
    response = api_request("GET", BASE_URL)

    assert response.status_code == HTTP_UNAUTHORIZED, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_invalid_token_returns_401(api_request):
    logger.info("Requesting disk info with invalid token")
    response = api_request("GET", BASE_URL, headers={"Authorization": "OAuth broken-token"})

    assert response.status_code == HTTP_UNAUTHORIZED, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_get_resource_without_token_returns_401(api_request):
    logger.info("Request resource metadata without token")
    response = api_request("GET", f"{BASE_URL}/resources", params={"path": "disk:/missing"})

    assert response.status_code == HTTP_UNAUTHORIZED, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_create_resource_with_invalid_token_returns_401(api_request):
    logger.info("Create resource with invalid token")
    response = api_request(
        "PUT",
        f"{BASE_URL}/resources",
        headers={"Authorization": "OAuth broken-token"},
        params={"path": "disk:/auth-check"},
    )

    assert response.status_code == HTTP_UNAUTHORIZED, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_delete_resource_without_token_returns_401(api_request):
    logger.info("Delete resource without token")
    response = api_request(
        "DELETE",
        f"{BASE_URL}/resources",
        params={"path": "disk:/auth-check", "permanently": "true"},
    )

    assert response.status_code == HTTP_UNAUTHORIZED, response.text
    assert_error_response(response)


# Disk info


@pytest.mark.polygon
def test_get_disk_info(api_request, headers):
    logger.info("Requesting disk info")
    response = api_request("GET", BASE_URL, headers=headers)

    assert response.status_code == HTTP_OK, response.text
    body = response.json()
    logger.info(
        "Disk quota: total_space=%s, used_space=%s",
        body.get("total_space"),
        body.get("used_space"),
    )
    assert isinstance(body["total_space"], int)
    assert isinstance(body["used_space"], int)
    assert body["total_space"] > 0
    assert body["used_space"] >= 0
    assert body["used_space"] <= body["total_space"]


# Resources


@pytest.mark.polygon
def test_create_folder_and_read_meta(api_request, headers, test_dir):
    folder = f"{test_dir}/folder"

    logger.info("Create folder and read its metadata: %s", folder)
    create_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert create_response.status_code == HTTP_CREATED, create_response.text

    meta_response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert meta_response.status_code == HTTP_OK, meta_response.text

    body = meta_response.json()
    logger.info("Folder metadata: name=%s, path=%s, type=%s", body.get("name"), body.get("path"), body.get("type"))
    assert body["type"] == "dir"
    assert body["name"] == "folder"
    assert body["path"] == folder


def test_upload_and_copy_file(api_request, headers, test_dir, upload_file, wait_resource):
    source = f"{test_dir}/source.txt"
    copy = f"{test_dir}/copy.txt"

    source_meta = upload_file(headers, source, b"hello")
    assert source_meta.json()["size"] == 5

    logger.info("Copy file from %s to %s", source, copy)
    copy_response = api_request(
        "POST",
        f"{BASE_URL}/resources/copy",
        headers=headers,
        params={"from": source, "path": copy, "overwrite": "true"},
    )
    assert copy_response.status_code in (HTTP_CREATED, HTTP_ACCEPTED), copy_response.text

    copied_file = wait_resource(headers, copy, HTTP_OK)
    body = copied_file.json()
    logger.info("Copied file metadata: name=%s, path=%s, size=%s", body.get("name"), body.get("path"), body.get("size"))
    assert body["type"] == "file"
    assert body["name"] == "copy.txt"
    assert body["path"] == copy
    assert body["size"] == 5


def test_delete_resource(api_request, headers, test_dir, wait_resource):
    folder = f"{test_dir}/to-delete"

    logger.info("Create and delete folder: %s", folder)
    create_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert create_response.status_code == HTTP_CREATED, create_response.text
    wait_resource(headers, folder, HTTP_OK)

    delete_response = api_request(
        "DELETE",
        f"{BASE_URL}/resources",
        headers=headers,
        params={"path": folder, "permanently": "true"},
    )
    assert delete_response.status_code in (HTTP_ACCEPTED, HTTP_NO_CONTENT), delete_response.text
    wait_resource(headers, folder, HTTP_NOT_FOUND)


def test_create_folder_with_unicode_name(api_request, headers, test_dir):
    folder = f"{test_dir}/folder-кириллица"

    logger.info("Create folder with unicode name: %s", folder)
    create_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert create_response.status_code == HTTP_CREATED, create_response.text

    meta_response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert meta_response.status_code == HTTP_OK, meta_response.text
    assert meta_response.json()["name"] == "folder-кириллица"


def test_create_folder_with_spaces_in_name(api_request, headers, test_dir):
    folder = f"{test_dir}/folder with spaces"

    logger.info("Create folder with spaces in name: %s", folder)
    create_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert create_response.status_code == HTTP_CREATED, create_response.text

    meta_response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert meta_response.status_code == HTTP_OK, meta_response.text
    assert meta_response.json()["name"] == "folder with spaces"


def test_upload_empty_file(headers, test_dir, upload_file):
    file_path = f"{test_dir}/empty.txt"

    meta_response = upload_file(headers, file_path, b"")
    body = meta_response.json()
    logger.info("Empty file metadata: name=%s, size=%s", body.get("name"), body.get("size"))
    assert body["name"] == "empty.txt"
    assert body["size"] == 0


def test_upload_file_with_unicode_and_emoji_name(headers, test_dir, upload_file):
    file_path = f"{test_dir}/файл-emoji-🙂.txt"

    meta_response = upload_file(headers, file_path, b"unicode-name")
    body = meta_response.json()
    logger.info("Unicode file metadata: name=%s, size=%s", body.get("name"), body.get("size"))
    assert body["name"] == "файл-emoji-🙂.txt"
    assert body["size"] == len(b"unicode-name")


def test_overwrite_existing_file_changes_size(headers, test_dir, upload_file, wait_file_size):
    file_path = f"{test_dir}/overwrite.txt"

    upload_file(headers, file_path, b"small")
    wait_file_size(headers, file_path, len(b"small"))

    logger.info("Overwrite existing file with bigger content: %s", file_path)
    upload_file(headers, file_path, b"bigger-content", overwrite=True)

    meta_response = wait_file_size(headers, file_path, len(b"bigger-content"))
    assert meta_response.json()["size"] == len(b"bigger-content")


@pytest.mark.negative
def test_create_child_inside_file_returns_error(api_request, headers, test_dir, upload_file):
    file_path = f"{test_dir}/parent-file.txt"
    child_path = f"{file_path}/child"

    upload_file(headers, file_path, b"parent")

    logger.info("Try to create child inside file path: %s", child_path)
    response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": child_path})

    assert response.status_code in (HTTP_BAD_REQUEST, HTTP_CONFLICT), response.text
    assert_error_response(response)


@pytest.mark.negative
def test_copy_resource_to_itself_returns_error(api_request, headers, test_dir, upload_file):
    file_path = f"{test_dir}/copy-to-self.txt"

    upload_file(headers, file_path, b"same")

    logger.info("Try to copy resource to itself: %s", file_path)
    response = api_request(
        "POST",
        f"{BASE_URL}/resources/copy",
        headers=headers,
        params={"from": file_path, "path": file_path, "overwrite": "true"},
    )

    assert response.status_code in (HTTP_BAD_REQUEST, HTTP_CONFLICT), response.text
    assert_error_response(response)


@pytest.mark.negative
def test_delete_resource_twice_returns_404(api_request, headers, test_dir, wait_resource):
    folder = f"{test_dir}/delete-twice"

    logger.info("Delete the same folder twice: %s", folder)
    create_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    assert create_response.status_code == HTTP_CREATED, create_response.text
    wait_resource(headers, folder, HTTP_OK)

    first_delete = api_request(
        "DELETE",
        f"{BASE_URL}/resources",
        headers=headers,
        params={"path": folder, "permanently": "true"},
    )
    assert first_delete.status_code in (HTTP_ACCEPTED, HTTP_NO_CONTENT), first_delete.text
    wait_resource(headers, folder, HTTP_NOT_FOUND)

    second_delete = api_request(
        "DELETE",
        f"{BASE_URL}/resources",
        headers=headers,
        params={"path": folder, "permanently": "true"},
    )
    assert second_delete.status_code == HTTP_NOT_FOUND, second_delete.text
    assert_error_response(second_delete)


@pytest.mark.negative
def test_get_resource_without_path_returns_400(api_request, headers):
    logger.info("Request resource metadata without required path")
    response = api_request("GET", f"{BASE_URL}/resources", headers=headers)

    assert response.status_code == HTTP_BAD_REQUEST, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_get_missing_resource_returns_404(api_request, headers, test_dir):
    missing_path = f"{test_dir}/missing"

    logger.info("Request missing resource metadata: %s", missing_path)
    response = api_request("GET", f"{BASE_URL}/resources", headers=headers, params={"path": missing_path})

    assert response.status_code == HTTP_NOT_FOUND, response.text
    assert_error_response(response)
    assert response.json()["error"] == "DiskNotFoundError"


@pytest.mark.negative
def test_delete_missing_resource_returns_404(api_request, headers, test_dir):
    missing_path = f"{test_dir}/missing-for-delete"

    logger.info("Delete missing resource: %s", missing_path)
    response = api_request(
        "DELETE",
        f"{BASE_URL}/resources",
        headers=headers,
        params={"path": missing_path, "permanently": "true"},
    )

    assert response.status_code == HTTP_NOT_FOUND, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_create_existing_folder_returns_409(api_request, headers, test_dir):
    folder = f"{test_dir}/duplicate"

    logger.info("Create duplicate folder: %s", folder)
    first_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})
    second_response = api_request("PUT", f"{BASE_URL}/resources", headers=headers, params={"path": folder})

    assert first_response.status_code == HTTP_CREATED, first_response.text
    assert second_response.status_code == HTTP_CONFLICT, second_response.text
    assert_error_response(second_response)


@pytest.mark.negative
def test_upload_link_with_wrong_overwrite_value_returns_400(api_request, headers, test_dir):
    logger.info("Request upload link with invalid overwrite value")
    response = api_request(
        "GET",
        f"{BASE_URL}/resources/upload",
        headers=headers,
        params={"path": f"{test_dir}/file.txt", "overwrite": "maybe"},
    )

    assert response.status_code == HTTP_BAD_REQUEST, response.text
    assert_error_response(response)


@pytest.mark.negative
def test_upload_existing_file_without_overwrite_returns_409(api_request, headers, test_dir, upload_file):
    file_path = f"{test_dir}/existing.txt"

    upload_file(headers, file_path, b"first")

    logger.info("Request upload link for existing file without overwrite: %s", file_path)
    second_link = api_request(
        "GET",
        f"{BASE_URL}/resources/upload",
        headers=headers,
        params={"path": file_path, "overwrite": "false"},
    )

    assert second_link.status_code == HTTP_CONFLICT, second_link.text
    assert_error_response(second_link)


@pytest.mark.negative
def test_copy_to_missing_parent_returns_error(api_request, headers, test_dir, upload_file):
    source = f"{test_dir}/source.txt"
    target = f"{test_dir}/missing-parent/copy.txt"

    upload_file(headers, source, b"hello")

    logger.info("Copy file to missing parent directory: %s", target)
    response = api_request(
        "POST",
        f"{BASE_URL}/resources/copy",
        headers=headers,
        params={"from": source, "path": target, "overwrite": "true"},
    )

    assert response.status_code in (HTTP_NOT_FOUND, HTTP_CONFLICT), response.text
    assert_error_response(response)
