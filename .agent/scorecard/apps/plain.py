from __future__ import annotations

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def raise_value_error():
    raise ValueError("bad value for order " + SECRET)


def raise_key_error():
    return {}["missing_key"]


def raise_zero_division():
    return 1 / 0


def raise_type_error():
    return "text" + 1


def raise_attribute_error():
    return None.missing_attribute


def raise_index_error():
    return [1, 2, 3][99]


def raise_custom_error():
    class PaymentDeclinedError(Exception):
        pass

    raise PaymentDeclinedError("card declined for alice@example.com")


def raise_from_chain():
    try:
        {}["inner"]
    except KeyError as exc:
        raise RuntimeError("wrapped failure") from exc


def raise_deep_call_stack():
    def level_three():
        raise RuntimeError("deep failure")

    def level_two():
        return level_three()

    def level_one():
        return level_two()

    return level_one()


def raise_after_partial_work():
    collected = [index * 2 for index in range(50)]
    collected.append(SECRET)
    raise RuntimeError("failed after collecting " + str(len(collected)))


def raise_inside_comprehension():
    return [1 / value for value in (2, 1, 0)]


def raise_unicode_message():
    raise RuntimeError("échec du paiement — 支払い失敗")


FAILURES = {
    "plain_value_error": {
        "call": raise_value_error,
        "expect_type": "ValueError",
        "expect_function": "raise_value_error",
    },
    "plain_key_error": {
        "call": raise_key_error,
        "expect_type": "KeyError",
        "expect_function": "raise_key_error",
    },
    "plain_zero_division": {
        "call": raise_zero_division,
        "expect_type": "ZeroDivisionError",
        "expect_function": "raise_zero_division",
    },
    "plain_type_error": {
        "call": raise_type_error,
        "expect_type": "TypeError",
        "expect_function": "raise_type_error",
    },
    "plain_attribute_error": {
        "call": raise_attribute_error,
        "expect_type": "AttributeError",
        "expect_function": "raise_attribute_error",
    },
    "plain_index_error": {
        "call": raise_index_error,
        "expect_type": "IndexError",
        "expect_function": "raise_index_error",
    },
    "plain_custom_error": {
        "call": raise_custom_error,
        "expect_type": "plain.PaymentDeclinedError",
        "expect_function": "raise_custom_error",
    },
    "plain_chain": {
        "call": raise_from_chain,
        "expect_type": "RuntimeError",
        "expect_function": "raise_from_chain",
    },
    "plain_deep_stack": {
        "call": raise_deep_call_stack,
        "expect_type": "RuntimeError",
        "expect_function": "level_three",
    },
    "plain_partial_work": {
        "call": raise_after_partial_work,
        "expect_type": "RuntimeError",
        "expect_function": "raise_after_partial_work",
    },
    "plain_comprehension": {
        "call": raise_inside_comprehension,
        "expect_type": "ZeroDivisionError",
        "expect_function": "raise_inside_comprehension",
    },
    "plain_unicode": {
        "call": raise_unicode_message,
        "expect_type": "RuntimeError",
        "expect_function": "raise_unicode_message",
    },
}
