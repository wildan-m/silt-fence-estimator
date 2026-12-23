"""What can be set from outside, and that the template tells the truth about it."""

import re
from pathlib import Path

import pytest

from silt_fence_estimator import cli
from silt_fence_estimator.desk.settings import SEEDED_PASSWORD, Settings, load_env_file

TEMPLATE = Path(__file__).parent.parent / ".env.template"


def test_the_template_names_every_setting_and_holds_the_defaults() -> None:
    lines = [line.split("=", 1) for line in TEMPLATE.read_text().splitlines() if line and not line.startswith("#")]
    source = Path(Settings.__module__.replace(".", "/") + ".py")
    named = set(re.findall(r"SILT_FENCE_[A-Z_]+", (TEMPLATE.parent / "src" / source).read_text()))
    assert {name for name, _ in lines} == named
    assert Settings.read(dict(lines)) == Settings.read({}) == Settings()


def test_an_https_address_goes_into_links_and_secures_the_cookie() -> None:
    settings = Settings.read({"SILT_FENCE_PUBLIC_URL": "https://desk.toeline.test/", "SILT_FENCE_PORT": "9000"})
    assert (settings.public_url, settings.secure_cookies, settings.port) == ("https://desk.toeline.test", True, 9000)
    assert not Settings.read({"SILT_FENCE_PUBLIC_URL": "http://desk.toeline.test"}).secure_cookies


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("SILT_FENCE_PUBLIC_URL", "desk.toeline.test"),
        ("SILT_FENCE_PUBLIC_URL", "https://"),
        ("SILT_FENCE_PORT", "eighty"),
        ("SILT_FENCE_PORT", "0"),
        ("SILT_FENCE_PORT", "70000"),
    ],
)
def test_a_setting_that_cannot_work_stops_the_start_and_is_named(
    name: str, value: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(name, value)
    monkeypatch.setattr(cli, "_serve", lambda *_: pytest.fail("the desk was started all the same"))
    assert cli.main(["serve"]) == 1
    assert name in capsys.readouterr().out
    assert not list(tmp_path.iterdir())


def test_what_is_set_already_wins_over_the_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SILT_FENCE_PORT", "9000")
    monkeypatch.delenv("SILT_FENCE_OFFICE_PASSWORD", raising=False)
    monkeypatch.setenv("SILT_FENCE_OFFLINE", "yes")
    file = tmp_path / ".env"
    file.write_text("# a note\nSILT_FENCE_PORT=1\n SILT_FENCE_OFFICE_PASSWORD = 'open sesame'\nnonsense\n")
    load_env_file(file)
    settings = Settings.read()
    assert (settings.port, settings.office_password, settings.allow_network) == (9000, "open sesame", False)
    assert settings.office_password != SEEDED_PASSWORD
    load_env_file(tmp_path / "not-there")
