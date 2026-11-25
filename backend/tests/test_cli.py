"""`python -m axiom check` (backend/axiom/cli.py): exit codes, reports, witness export and replay."""
import json
from xml.etree import ElementTree
from conftest import ROOT
from axiom import cli

POLICY = str(ROOT / "examples" / "policies" / "transfer-v1.json")

def test_equivalent_implementations_exit_zero(tmp_path, capsys):
    out = tmp_path / "s.json"
    assert cli.main(["check", "--policy", POLICY, "--adapter", "ref_vm", "--adapter", "ref_sql", "--cases", "200", "--json", str(out)]) == cli.EXIT_OK
    s = json.loads(out.read_text())
    assert s["cases"] == 200 and s["totals"]["divergences"] == 0 and {a["adapter"] for a in s["adapters"]} == {"ref_vm", "ref_sql"}
    assert "no divergence" in capsys.readouterr().out

def test_seeded_fault_fails_with_junit_and_replayable_witness(tmp_path):
    junit, wdir = tmp_path / "j.xml", tmp_path / "wit"
    rc = cli.main(["check", "--policy", POLICY, "--adapter", "ref_vm", "--adapter", "fault.transfer.T1.04", "--cases", "300", "--junit", str(junit), "--export-witnesses", str(wdir)])
    assert rc == cli.EXIT_DIVERGENCE
    suite = ElementTree.parse(junit).getroot()
    assert suite.get("failures") == "1"
    failed = [c.get("name") for c in suite.iter("testcase") if c.find("failure") is not None]
    assert failed == ["fault.transfer.T1.04"]
    files = sorted(wdir.glob("*.json")); assert files
    doc = json.loads(files[0].read_text()); assert doc["expected"] != doc["observed"] and doc["scenarios"][0]["action"]["type"] == "transfer"
    # the exported witness alone is a regression test: one supplied case still exposes the fault and passes the reference
    assert cli.main(["check", "--policy", POLICY, "--adapter", "fault.transfer.T1.04", "--scenarios", str(files[0]), "--cases", "1", "--quiet"]) == cli.EXIT_DIVERGENCE
    assert cli.main(["check", "--policy", POLICY, "--adapter", "ref_vm", "--scenarios", str(files[0]), "--cases", "1", "--quiet"]) == cli.EXIT_OK

def test_fail_on_never_and_usage_errors(tmp_path, capsys):
    assert cli.main(["check", "--policy", POLICY, "--adapter", "fault.transfer.T1.04", "--cases", "300", "--fail-on", "never", "--quiet"]) == cli.EXIT_OK
    assert cli.main(["check", "--policy", POLICY, "--adapter", "no-such-adapter"]) == cli.EXIT_ERROR
    assert cli.main(["check", "--policy", str(tmp_path / "missing.json"), "--adapter", "ref_vm"]) == cli.EXIT_ERROR
    bad = tmp_path / "bad.json"; bad.write_text(json.dumps({"ir_version": "1.0"}))
    assert cli.main(["check", "--policy", str(bad), "--adapter", "ref_vm"]) == cli.EXIT_ERROR
    assert "policy is invalid" in capsys.readouterr().err
