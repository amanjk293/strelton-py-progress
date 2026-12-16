from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import secret_scan  # noqa: E402


def test_secret_scan_finds_token_and_redacts_preview(tmp_path: Path) -> None:
    token = "ghp_" + "a" * 36
    target = tmp_path / "leak.txt"
    target.write_text(f"token={token}\n", encoding="utf-8")
    findings = secret_scan.scan([tmp_path])
    assert len(findings) == 1
    assert findings[0].kind == "github-token"
    assert token not in findings[0].preview


def test_secret_scan_finds_aws_identifiers(tmp_path: Path) -> None:
    target = tmp_path / "cloud.txt"
    target.write_text(
        "key=" + "AKIA" + "A" * 16 + "\n"
        "arn=" + "arn:" + "aws:iam::" + "1" * 12 + ":role/example\n"
        "instance=" + "i-" + "0123456789abcdef0" + "\n",
        encoding="utf-8",
    )
    kinds = {finding.kind for finding in secret_scan.scan([tmp_path])}
    assert kinds == {"aws-access-key", "aws-arn", "aws-instance-id"}


def test_secret_scan_distinguishes_public_and_private_ipv4(tmp_path: Path) -> None:
    target = tmp_path / "ips.txt"
    public_ip = ".".join(["93", "184", "216", "34"])
    target.write_text(f"private 10.1.2.3\npublic {public_ip}\n", encoding="utf-8")
    findings = secret_scan.scan([tmp_path])
    assert [finding.kind for finding in findings] == ["public-ipv4"]


def test_secret_scan_reads_wheels(tmp_path: Path) -> None:
    target = tmp_path / "artifact.whl"
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("package/leak.py", "token=" + "ghp_" + "b" * 36)
    findings = secret_scan.scan([target])
    assert len(findings) == 1
    assert findings[0].kind == "github-token"
    assert "!" in findings[0].path


def test_secret_scan_ignores_marked_fixture_lines(tmp_path: Path) -> None:
    target = tmp_path / "fixture.py"
    target.write_text('KEY = "AKIA' + "A" * 16 + '"  # secret-scan: ignore\n')
    assert secret_scan.scan([tmp_path]) == []


def test_secret_scan_clean_tree_exits_zero(tmp_path: Path, capsys) -> None:
    (tmp_path / "ok.txt").write_text("nothing to see\n", encoding="utf-8")
    assert secret_scan.main([str(tmp_path)]) == 0
    assert "0 finding(s)" in capsys.readouterr().out
