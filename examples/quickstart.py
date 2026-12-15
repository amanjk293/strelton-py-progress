import strelton

events = []

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    release="local",
    dry_run=True,
    handler=events.append,
)

def divide(a, b):
    return a / b


try:
    divide(1, 0)
except ZeroDivisionError as exc:
    event_id = strelton.capture_exception(exc)
    print("captured", event_id)

strelton.capture_message("checkout completed", severity="info")
strelton.flush(1.0)

print(events[0]["event_type"], events[0]["message"])
strelton.close()
