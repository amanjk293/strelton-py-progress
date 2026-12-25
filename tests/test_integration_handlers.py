from strelton.integrations._handlers import HandlerRegistry


def test_register_ignores_the_same_callback_twice():
    registry = HandlerRegistry()
    events: list[dict] = []
    registry.register("sqs", events.append)
    registry.register("sqs", events.append)
    assert registry.handlers("sqs") == (events.append,)


def test_dispatcher_fans_out_and_survives_a_raising_handler():
    registry = HandlerRegistry()
    first: list[dict] = []
    second: list[dict] = []

    def explode(payload):
        raise RuntimeError("subscriber exploded")

    registry.register("sqs", first.append)
    registry.register("sqs", explode)
    registry.register("sqs", second.append)

    registry.dispatcher("sqs")({"type": "messaging"})

    assert first == [{"type": "messaging"}]
    assert second == [{"type": "messaging"}]


def test_keys_are_isolated_and_the_dispatcher_is_stable():
    registry = HandlerRegistry()
    sqs: list[dict] = []
    nats: list[dict] = []
    registry.register("sqs", sqs.append)
    registry.register("nats", nats.append)

    dispatcher = registry.dispatcher("sqs")
    assert registry.dispatcher("sqs") is dispatcher

    registry.register("sqs", nats.append)
    dispatcher({"type": "messaging"})

    assert len(sqs) == 1
    assert len(nats) == 1


def test_clear_empties_every_key():
    registry = HandlerRegistry()
    events: list[dict] = []
    registry.register("sqs", events.append)
    registry.clear()

    assert registry.handlers("sqs") == ()
    registry.dispatcher("sqs")({"type": "messaging"})
    assert events == []
