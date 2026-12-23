"""NR: broker Docker — admettre les options qui retirent des privileges (A30-5)."""
from app.forge_docker_agent import decide


def test_options_reductrices_positives():
    base = decide(["run", "postgres:17-alpine"])
    assert base[0] == "ALLOW"

    cas_positifs = [
        ["run", "--cap-drop", "ALL", "postgres:17-alpine"],
        ["run", "--cap-drop=ALL", "postgres:17-alpine"],
        ["run", "--read-only", "postgres:17-alpine"],
        ["run", "--security-opt", "no-new-privileges:true", "postgres:17-alpine"],
        ["run", "--security-opt=no-new-privileges", "postgres:17-alpine"],
        [
            "run",
            "--cap-drop", "ALL",
            "--read-only",
            "--security-opt", "no-new-privileges:true",
            "postgres:17-alpine",
        ],
    ]
    for argv in cas_positifs:
        res = decide(argv)
        assert res[0] == "ALLOW", f"Attendu ALLOW pour {argv}, obtenu {res}"


def test_options_reductrices_negatives():
    cas_deny = [
        ["run", "--security-opt", "seccomp=unconfined", "postgres:17-alpine"],
        ["run", "--security-opt=apparmor=unconfined", "postgres:17-alpine"],
        ["run", "--security-opt", "no-new-privileges:false", "postgres:17-alpine"],
        ["run", "--security-opt", "label=disable", "postgres:17-alpine"],
    ]
    for argv in cas_deny:
        res = decide(argv)
        assert res[0] == "DENY", f"Attendu DENY pour {argv}, obtenu {res}"

    assert decide(["run", "--cap-add", "NET_ADMIN", "postgres:17-alpine"])[0] != "ALLOW"
    assert decide(["run", "postgres:17-alpine", "--security-opt"])[0] != "ALLOW"
