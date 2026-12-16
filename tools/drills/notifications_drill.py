import json

from strelton.ops.notifications import (
    Alert,
    AlertRouter,
    DiscordNotifier,
    GitHubIssueNotifier,
    PagerDutyNotifier,
    SlackNotifier,
    TeamsNotifier,
)


def main() -> int:
    captured = []

    def transport(url, payload, headers, timeout):
        captured.append((url, payload))
        return 202, ""

    router = AlertRouter(
        [
            SlackNotifier("https://slack.example", transport=transport),
            TeamsNotifier("https://teams.example", transport=transport),
            DiscordNotifier("https://discord.example", transport=transport),
            PagerDutyNotifier("routing-key", transport=transport),
            GitHubIssueNotifier("token", "org/repo", transport=transport),
        ],
        min_severity="warning",
        dedupe_window=60,
    )
    alert = Alert(
        "API errors",
        "5xx rate is above threshold",
        "error",
        "api-5xx",
        "https://strelton.example/issues/1",
    )
    results = router.send(alert, now=0)
    checks = {
        "fanout": len(results) == 5 and all(result.ok for result in results),
        "slack": "API errors" in captured[0][1]["text"],
        "teams": captured[1][1]["@type"] == "MessageCard",
        "discord": "API errors" in captured[2][1]["content"],
        "pagerduty": captured[3][1]["dedup_key"] == "api-5xx",
        "issue": captured[4][1]["title"] == "API errors",
        "dedupe": router.send(alert, now=30) == [],
        "severity": router.send(Alert("noise", severity="info"), now=100) == [],
    }
    print(json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
