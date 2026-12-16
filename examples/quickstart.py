
import strelton

assert strelton.init(dsn="https://bra_test_" + "f" * 24 + "@localhost/1", dry_run=True)

try:
    _ = 1 / 0
except ZeroDivisionError:
    event_id = strelton.capture_exception()
    print("captured", event_id)

strelton.flush(1.0)
print(strelton.stats()["delivered"], "event(s) delivered")
