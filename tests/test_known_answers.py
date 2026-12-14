"""pytest wrapper around the known-answer tests (pinz.kat). ngspice-dependent
checks are skipped where ngspice is not installed (e.g. some CI runners)."""
import pytest

from pinz import kat, spice


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    return kat.run_all(str(tmp_path_factory.mktemp("kat")), echo=lambda *a: None,
                       include_spice=spice.find_ngspice()[0] is not None)


def test_no_failures(report):
    failed = [r for r in report.rows if r[5] == "FAIL"]
    assert not failed, "\n".join(" | ".join(r) for r in failed)


def test_parse_eng():
    from pinz.packages import parse_eng
    assert parse_eng("3 nH") == pytest.approx(3e-9)
    assert parse_eng("16p") == pytest.approx(16e-12)
    assert parse_eng("1meg") == pytest.approx(1e6)
    assert parse_eng("3m") == pytest.approx(3e-3)


def test_project_roundtrip(tmp_path):
    from pinz import packages
    from pinz.project import Project
    pr = Project(device="74HC04", package=packages.get("BGA-64"))
    pr.set("c_die", 21e-12)
    pr.package.pins[5] = packages.RLC(0.1, 2e-9, 0.5e-12)
    pr.save(tmp_path / "p.json")
    q = Project.load(tmp_path / "p.json")
    assert q.values()["c_die"] == pytest.approx(21e-12)
    assert q.package.pin(5).l == pytest.approx(2e-9)
    f, z1 = pr.z_first_order()
    _, z2 = q.z_first_order()
    assert abs(z1 - z2).max() == 0
