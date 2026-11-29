import subprocess

import pytest

from deckplay_core import rollback

C1, C2 = "a" * 64, "b" * 64
LOG = f"""        ID: io.github.p2rmy5ks88_design.DeckPlay
       Ref: app/io.github.p2rmy5ks88_design.DeckPlay/x86_64/stable
    Commit: {C1}
   Subject: DeckPlay 0.3.0
      Date: 2026-12-01 10:00:00 +0000

History:

   Subject: DeckPlay 0.3.0
      Date: 2026-12-01 10:00:00 +0000
    Commit: {C1}

   Subject: DeckPlay 0.2.0
      Date: 2026-11-20 10:00:00 +0000
    Commit: {C2}
"""


def fake_run(outputs, calls):
    def run(cmd, **kw):
        calls.append(cmd)
        for prefix, (code, out) in outputs.items():
            if " ".join(cmd).find(prefix) >= 0:
                return subprocess.CompletedProcess(cmd, code, out, "err")
        return subprocess.CompletedProcess(cmd, 1, "", "unexpected")
    return run


def test_parse_log_dedupes_commits():
    versions = rollback.parse_log(LOG)
    assert [v.commit for v in versions] == [C1, C2]
    assert versions[1].subject == "DeckPlay 0.2.0"


def test_list_versions_and_rollback():
    calls = []
    run = fake_run({"--show-origin": (0, "deckplay\n"), "remote-info": (0, LOG),
                    "update": (0, "")}, calls)
    assert len(rollback.list_versions(run)) == 2
    rollback.rollback(C2, run)
    assert calls[-1][-2:] == [f"--commit={C2}", rollback.APP_ID]


def test_bundle_install_has_no_history_and_bad_ids_rejected():
    run = fake_run({"--show-origin": (0, "\n")}, [])
    with pytest.raises(RuntimeError):
        rollback.list_versions(run)
    with pytest.raises(ValueError):
        rollback.rollback("main; rm -rf ~")


def test_cli_rollback_needs_consent(tmp_path):
    from deckplay_core.cli import main
    assert main(["--home", str(tmp_path), "rollback", C2]) == 4
