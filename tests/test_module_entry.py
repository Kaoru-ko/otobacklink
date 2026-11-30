import subprocess
import sys


def test_python_m_otobacklink_version():
    result = subprocess.run(
        [sys.executable, "-m", "otobacklink", "-version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0
    assert "otobacklink v" in result.stdout


def test_python_m_otobacklink_read_help():
    result = subprocess.run(
        [sys.executable, "-m", "otobacklink", "read", "-h"],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0
    assert "-json" in result.stdout
    assert "-silent" in result.stdout
