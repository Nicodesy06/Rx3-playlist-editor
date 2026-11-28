from rx3lm.cli import main


def test_cli_flow(stick, capsys):
    s = str(stick)
    assert main([s, "tree"]) == 0
    assert "INBOX  (100)" in capsys.readouterr().out
    assert main([s, "move", "INBOX", "SETS/WARM UP", "1-3"]) == 0
    assert main([s, "contains", "2"]) == 0
    assert capsys.readouterr().out.strip().endswith("SETS/WARM UP")
    assert main([s, "delete", "MAYBE"]) == 2          # needs --yes
    assert main([s, "delete", "MAYBE", "--yes"]) == 0
    assert main([s, "undo"]) == 0
    assert main([s, "validate"]) == 0
    assert main([s, "add", "NOPE", "1"]) == 2
    capsys.readouterr()
    assert main([s, "log"]) == 0
    out = capsys.readouterr().out
    assert out.count("committed") == 3
