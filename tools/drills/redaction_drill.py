import json
import time
from typing import Any

from ingest.simulator import IngestServer

import strelton
from strelton.redaction import RedactionPolicy, Redactor


def main() -> int:
    github = "ghp_" + "a" * 36
    aws = "AKIA" + "A" * 16
    jwt = "eyJ" + "a" * 10 + "." + "b" * 10 + "." + "c" * 10
    private_key = (
        "-----BEGIN " + "RSA PRIVATE KEY-----\n"
        + "x" * 20
        + "\n-----END RSA PRIVATE KEY-----"
    )
    card = "4111 1111 1111 1111"
    ssn = "123-45-6789"
    pan = "ABCPE1234F"
    aadhaar = "234567890124"
    iban = "GB82WEST12345698765432"
    ifsc = "HDFC0001234"
    upi = "alice@okhdfcbank"
    phone = "+91 98765 43210"
    ip = "192.168.1.42"
    entropy = "Q2xhc3NpZmllZFNlY3JldFRva2VuMTIzNDU2Nzg5MA"
    url = "postgres://user:secret@db.example/app"
    build = "a1b2c3d4e5f60718293a4b5c6d7e8f9012345678"
    password = "hunter2"
    gitlab = "glpat-" + "a" * 20
    npm = "npm_" + "b" * 36
    sendgrid = "SG." + "c" * 16 + "." + "d" * 16
    anthropic = "sk-ant-" + "e" * 24
    huggingface = "hf_" + "f" * 34
    openai = "sk-proj-" + "a" * 30
    telegram = "123456789:" + "A" * 35
    discord_webhook = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 30
    slack_webhook = "https://hooks.slack.com/services/T00000000/B00000000/" + "c" * 24
    shopify = "shpat_" + "1" * 32
    gitlab_trigger = "glptt-" + "x" * 24
    linear = "lin_api_" + "y" * 40
    vault = "hvs." + "A" * 40
    doppler = "dp.st." + "b" * 43
    postman = "PMAK-" + "c" * 24
    planetscale = "pscale_tkn_" + "d" * 32
    supabase = "sbp_" + "e" * 40
    digitalocean = "dop_v1_" + "1" * 64
    terraform = "atlasv1." + "z" * 60
    pulumi = "pul-" + "2" * 40
    mailgun = "key-" + "3" * 32
    twilio = "SK" + "4" * 32
    payload = {
        "github": github,
        "aws": aws,
        "jwt": jwt,
        "private": private_key,
        "card": card,
        "ssn": ssn,
        "pan": pan,
        "aadhaar": aadhaar,
        "iban": iban,
        "ifsc": ifsc,
        "upi": upi,
        "phone": phone,
        "ip": ip,
        "entropy": entropy,
        "url": url,
        "build": build,
        "password": password,
        "gitlab": gitlab,
        "npm": npm,
        "sendgrid": sendgrid,
        "anthropic": anthropic,
        "huggingface": huggingface,
        "openai": openai,
        "telegram": telegram,
        "discord_webhook": discord_webhook,
        "slack_webhook": slack_webhook,
        "shopify": shopify,
        "gitlab_trigger": gitlab_trigger,
        "linear": linear,
        "vault": vault,
        "doppler": doppler,
        "postman": postman,
        "planetscale": planetscale,
        "supabase": supabase,
        "digitalocean": digitalocean,
        "terraform": terraform,
        "pulumi": pulumi,
        "mailgun": mailgun,
        "twilio": twilio,
        "safe": "hello",
        "nested": {"token": github, "items": [github, "hello"]},
    }
    redactor = Redactor()
    output, stats = redactor.redact_with_stats(payload)
    encoded = json.dumps(output, sort_keys=True)
    checks = {
        "github": github not in encoded,
        "aws": aws not in encoded,
        "jwt": jwt not in encoded,
        "private": private_key not in encoded,
        "card": card not in encoded,
        "ssn": ssn not in encoded,
        "pan": pan not in encoded,
        "aadhaar": aadhaar not in encoded,
        "iban": iban not in encoded,
        "ifsc": ifsc not in encoded,
        "upi": upi not in encoded,
        "phone": phone not in encoded,
        "ip": ip not in encoded,
        "entropy": entropy not in encoded,
        "url": url not in encoded,
        "password": password not in encoded,
        "gitlab": gitlab not in encoded,
        "npm": npm not in encoded,
        "sendgrid": sendgrid not in encoded,
        "anthropic": anthropic not in encoded,
        "huggingface": huggingface not in encoded,
        "openai": openai not in encoded,
        "telegram": telegram not in encoded,
        "discord_webhook": discord_webhook not in encoded,
        "slack_webhook": slack_webhook not in encoded,
        "shopify": shopify not in encoded,
        "gitlab_trigger": gitlab_trigger not in encoded,
        "linear": linear not in encoded,
        "vault": vault not in encoded,
        "doppler": doppler not in encoded,
        "postman": postman not in encoded,
        "planetscale": planetscale not in encoded,
        "supabase": supabase not in encoded,
        "digitalocean": digitalocean not in encoded,
        "terraform": terraform not in encoded,
        "pulumi": pulumi not in encoded,
        "mailgun": mailgun not in encoded,
        "twilio": twilio not in encoded,
        "marker": "[Filtered]" in encoded,
        "build": output["build"] == build,
        "safe": output["safe"] == "hello",
        "ip_truncated": output["ip"] == "192.168.1.0",
        "key_rule": output["password"] == "[Filtered]",
        "idempotent": redactor.redact(output) == output,
        "stats": stats["keys"] >= 2 and stats["patterns"] >= 5 and stats["entropy"] >= 1,
    }
    allowed = Redactor(
        RedactionPolicy(allow_keys=frozenset({"token"}))
    ).redact({"token": "public-value", "password": password})
    checks["allowlist"] = (
        allowed["token"] == "public-value" and allowed["password"] == "[Filtered]"
    )
    checks["ip_keep"] = (
        Redactor(RedactionPolicy(ip="keep")).redact({"ip": ip})["ip"] == ip
    )
    checks["ip_remove"] = (
        Redactor(RedactionPolicy(ip="remove")).redact({"ip": ip})["ip"]
        == "[Filtered]"
    )
    checks["custom_pattern"] = (
        Redactor(RedactionPolicy(patterns_add=(r"secret-[0-9]{4}",))).redact(
            "secret-1234"
        )
        == "[Filtered]"
    )
    checks["unsafe_pattern"] = (
        Redactor(RedactionPolicy(patterns_add=(r"(a+)+$",))).redact("aaaa")
        == "aaaa"
    )
    checks["entropy_off"] = (
        Redactor(RedactionPolicy(entropy=False)).redact(entropy) == entropy
    )
    oversized = redactor.redact({"blob": "x" * 100000})
    checks["oversized"] = str(oversized["blob"]).endswith("...[truncated]")
    started = time.perf_counter()
    adversarial = redactor.redact({"blob": "a" * 100000 + " " + github})
    elapsed = time.perf_counter() - started
    checks["adversarial"] = (
        elapsed < 1.0
        and isinstance(adversarial, dict)
        and github not in json.dumps(adversarial)
    )
    ingest = IngestServer().start()
    try:
        events: list[dict[str, Any]] = []
        dsn = f"http://bra_test_{'b' * 24}@127.0.0.1:{ingest.port}/demo"
        initialized = strelton.init(
            dsn=dsn,
            mode="inline",
            handler=events.append,
        )
        strelton.capture_message(f"token={github} password={password}")
        strelton.flush(2.0)
        strelton.close()
        received = json.dumps(ingest.requests(), sort_keys=True)
        checks["facade"] = (
            initialized
            and github not in json.dumps(events, sort_keys=True)
            and password not in json.dumps(events, sort_keys=True)
            and github not in received
            and password not in received
        )
    finally:
        ingest.stop()
    print(json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
