import strelton

events = []

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    environment="development",
    dry_run=True,
    handler=events.append,
    tracing=True,
    traces_sample_rate=1.0,
)

with strelton.start_span("checkout", op="function") as span:
    span.set_attribute("cart.items", 3)
    span.set_status("ok")

strelton.flush(1.0)
print("events", len(events))
strelton.close()
