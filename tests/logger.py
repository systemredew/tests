import logging


logger = logging.getLogger(__name__)


def assert_error_response(response):
    try:
        body = response.json()
    except ValueError as error:
        raise AssertionError(f"Response is not valid JSON: {response.text}") from error
    logger.info("API error payload: error=%s, message=%s", body.get("error"), body.get("message"))
    assert isinstance(body.get("error"), str)
    assert body["error"]
