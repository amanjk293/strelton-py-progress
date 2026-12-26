"""Section H reads a common request shape, so each decoder maps its own payload into it."""

from benchmarks.arena import decode, run


def test_bugsnag_maps_metadata_request_and_context_method():
    event = {
        "context": "GET /orders/48213",
        "metaData": {
            "request": {
                "url": "http://localhost/orders/48213",
                "headers": {"Host": "localhost", "X-Request-Id": "req-77"},
                "params": {},
            }
        },
    }

    request = decode._bugsnag_request(event)

    assert request["url"] == "http://localhost/orders/48213"
    assert request["method"] == "GET"
    assert request["headers"]["X-Request-Id"] == "req-77"
    assert request["query_string"] is None


def test_bugsnag_without_request_metadata_is_not_a_request():
    assert decode._bugsnag_request({"context": "GET /x"}) is None


def test_honeybadger_maps_cgi_data_and_flattens_query_params():
    payload = {
        "request": {
            "url": "http://localhost/orders/48213",
            "params": {"expand": ["items"], "currency": ["EUR"]},
            "cgi_data": {"Host": "localhost", "REQUEST_METHOD": "GET", "HTTP_COOKIE": {}},
        }
    }

    request = decode._honeybadger_request(payload)

    assert request["method"] == "GET"
    assert request["query_string"] == "expand=items&currency=EUR"
    assert request["headers"] is None


def test_honeybadger_counts_only_real_http_headers():
    payload = {
        "request": {
            "url": "http://localhost/orders/48213",
            "cgi_data": {"REQUEST_METHOD": "GET", "HTTP_X_REQUEST_ID": "req-77"},
        }
    }

    request = decode._honeybadger_request(payload)

    assert request["headers"] == {"HTTP_X_REQUEST_ID": "req-77"}


def test_ddtrace_maps_http_tags_and_header_prefix():
    meta = {
        "http.method": "GET",
        "http.url": "http://localhost/orders/48213?expand=items",
        "http.request.headers.x-request-id": "req-77",
        "http.route": "/orders/<order_id>",
    }

    request = decode._ddtrace_request(meta, "GET /orders/<order_id>")

    assert request["url"] == "http://localhost/orders/48213?expand=items"
    assert request["method"] == "GET"
    assert request["headers"] == {"x-request-id": "req-77"}
    assert request["query_string"] == "expand=items"
    assert request["route"] == "/orders/<order_id>"


def test_ddtrace_falls_back_to_the_span_resource_for_the_method():
    request = decode._ddtrace_request(
        {"flask.url_rule": "/orders/<order_id>"}, "GET /orders/<order_id>"
    )

    assert request["method"] == "GET"
    assert request["url"] is None
    assert request["route"] == "/orders/<order_id>"


def test_ddtrace_span_without_http_information_is_not_a_request():
    assert decode._ddtrace_request({"component": "flask"}, None) is None


def test_ddtrace_http_scenario_asks_for_partial_flush():
    spec = run.SDK_SPECS["ddtrace"]["http_env"]

    assert spec["DD_TRACE_PARTIAL_FLUSH_ENABLED"] == "1"
    assert all(isinstance(key, str) and isinstance(value, str) for key, value in spec.items())
    assert "http_env" not in run.SDK_SPECS["sentry"]
