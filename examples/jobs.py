import strelton

events = []

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    dry_run=True,
    handler=events.append,
)

strelton.monitor("nightly-report", schedule="0 2 * * *")
check_in_id = strelton.capture_checkin(
    monitor_slug="nightly-report",
    status="in_progress",
)

try:
    print("running report")
except Exception as exc:
    strelton.capture_checkin(
        monitor_slug="nightly-report",
        check_in_id=check_in_id,
        status="error",
        error=exc,
    )
    raise
else:
    strelton.capture_checkin(
        monitor_slug="nightly-report",
        check_in_id=check_in_id,
        status="ok",
    )

strelton.flush(1.0)
print("events", len(events))
strelton.close()
