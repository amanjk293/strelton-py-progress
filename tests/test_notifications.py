import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from strelton.ops.notifications import (
    Alert,
    AlertRouter,
    DiscordNotifier,
    PagerDutyNotifier,
    SlackNotifier,
    TeamsNotifier,
)


def test_notification_payloads_and_router_deduplication():
    captured = []

    def transport(url, payload, headers, timeout):
        captured.append((url, payload))
        return 202, ""

    notifiers = [
        SlackNotifier("https://slack.example", transport=transport),
        TeamsNotifier("https://teams.example", transport=transport),
        DiscordNotifier("https://discord.example", transport=transport),
        PagerDutyNotifier("routing-key", transport=transport),
    ]
    router = AlertRouter(notifiers, min_severity="warning", dedupe_window=60)
    alert = Alert(
        "API errors",
        "5xx rate is above threshold",
        "error",
        "api-5xx",
        "https://strelton.example/issues/1",
        {"service": "api"},
    )
    results = router.send(alert, now=0)
    assert len(results) == 4
    assert all(result.ok for result in results)
    assert "API errors" in captured[0][1]["text"]
    assert captured[1][1]["@type"] == "MessageCard"
    assert "API errors" in captured[2][1]["content"]
    assert captured[3][1]["dedup_key"] == "api-5xx"
    assert router.send(alert, now=30) == []
    assert len(router.send(alert, now=61)) == 4
    assert router.send(Alert("noise", severity="info"), now=200) == []
    assert len(router.send(Alert("down", severity="critical"), now=300)) == 4


def test_webhook_notifier_posts_json_to_real_http_server():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers["Content-Length"])
            self.server.payload = json.loads(self.rfile.read(length))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, fmt, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        notifier = SlackNotifier(f"http://127.0.0.1:{server.server_port}/")
        result = notifier.send(Alert("deploy failed", "release 1.4.0"))
    finally:
        server.shutdown()
        thread.join(timeout=5)
    assert result.ok
    assert result.status == 200
    assert server.payload["text"].startswith("*deploy failed*")


def test_issue_tracker_notifiers_build_provider_payloads():
    from strelton.ops.notifications import (
        GitHubIssueNotifier,
        GitLabIssueNotifier,
        JiraIssueNotifier,
        LinearIssueNotifier,
    )

    captured = []

    def transport(url, payload, headers, timeout):
        captured.append((url, payload, headers))
        return 201, ""

    notifiers = [
        GitHubIssueNotifier(
            "token", "org/repo", labels=["bug"], transport=transport
        ),
        GitLabIssueNotifier("token", "org/repo", labels=["bug"], transport=transport),
        JiraIssueNotifier(
            "https://jira.example", "a@example.com", "token", "OPS", transport=transport
        ),
        LinearIssueNotifier("key", "team", title_prefix="[api] ", transport=transport),
    ]
    router = AlertRouter(notifiers)
    results = router.send(
        Alert("boom", "body", "error", "fp", "https://strelton.example/1"),
        now=0,
    )
    assert all(result.ok for result in results)
    assert captured[0][0].endswith("/repos/org/repo/issues")
    assert captured[0][1]["labels"] == ["bug"]
    assert "org%2Frepo" in captured[1][0]
    assert captured[1][1]["labels"] == "bug"
    assert captured[2][0].endswith("/rest/api/2/issue")
    assert captured[2][1]["fields"]["project"]["key"] == "OPS"
    assert captured[2][2]["Authorization"].startswith("Basic ")
    assert captured[3][0] == "https://api.linear.app/graphql"
    assert captured[3][1]["variables"]["input"]["teamId"] == "team"
    assert captured[3][1]["variables"]["input"]["title"] == "[api] boom"
