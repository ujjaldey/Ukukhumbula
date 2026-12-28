"""Checks for GitHub Actions, release packaging and the Raspberry Pi installer."""

from __future__ import annotations

import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def _installer_function(installer: str, name: str) -> str:
    start = installer.index(f"{name}() {{")
    end = installer.index("\n}\n", start) + 3
    return installer[start:end]


def _driver_harness(
    tmp_path: Path, body: str, *, script_dir: Path | None = None
) -> subprocess.CompletedProcess[str]:
    installer = _read("packaging/memorias3-installer")
    functions = "\n\n".join(
        _installer_function(installer, name)
        for name in ("waveshare_driver_ready", "install_driver_files", "install_waveshare_driver")
    )
    bundle_root = tmp_path / "extracted"
    wave = bundle_root / "waveshare_epd"
    wave.mkdir(parents=True, exist_ok=True)
    (wave / "__init__.py").write_text("", encoding="utf-8")
    (wave / "epdconfig.py").write_text("# epdconfig\n", encoding="utf-8")
    (wave / "epd7in3e.py").write_text(
        "EPD = object\nEPD_WIDTH = 800\nEPD_HEIGHT = 480\n", encoding="utf-8"
    )
    install_dir = tmp_path / "install"
    deps_dir = tmp_path / "deps"
    wheels_dir = tmp_path / "wheels"
    for directory in (install_dir, deps_dir, wheels_dir):
        directory.mkdir(parents=True, exist_ok=True)
    q = shlex.quote
    harness = f"""\
set -euo pipefail
INSTALL_DIR={q(str(install_dir))}
DEPS_DIR={q(str(deps_dir))}
WHEELS_DIR={q(str(wheels_dir))}
SCRIPT_DIR={q(str(script_dir if script_dir is not None else bundle_root))}
VENV_PY={q(sys.executable)}
RUN_LOG=/dev/null
WAVESHARE_EPD_REF=unused
info() {{ :; }}
ok() {{ :; }}
warn() {{ :; }}
fail() {{ echo "FAIL: $*" >&2; exit 1; }}
run_as_user() {{ "$@"; }}
{functions}
{body}
"""
    script = tmp_path / "driver_harness.sh"
    script.write_text(harness, encoding="utf-8")
    return subprocess.run(
        ["bash", str(script)],
        cwd=bundle_root,
        capture_output=True,
        text=True,
        check=False,
    )


def test_driver_ready_rejects_bundle_shadowing_from_cwd(tmp_path: Path) -> None:
    result = _driver_harness(tmp_path, "waveshare_driver_ready epd7in3e")

    assert result.returncode != 0, result.stderr
    assert not (tmp_path / "deps" / "waveshare_epd" / "epd7in3e.py").exists()


def test_installer_copies_bundled_driver_and_can_recover_from_wheels_copy(
    tmp_path: Path,
) -> None:
    result = _driver_harness(tmp_path, "install_waveshare_driver epd7in3e")
    assert result.returncode == 0, result.stderr
    for base in (tmp_path / "deps" / "waveshare_epd", tmp_path / "wheels" / "waveshare_epd"):
        for name in ("__init__.py", "epdconfig.py", "epd7in3e.py"):
            assert (base / name).is_file()

    # Repair case: .deps lost, extracted bundle gone, retained wheels copy remains.
    deps_wave = tmp_path / "deps" / "waveshare_epd"
    for child in deps_wave.iterdir():
        child.unlink()
    deps_wave.rmdir()
    result = _driver_harness(
        tmp_path,
        "install_waveshare_driver epd7in3e",
        script_dir=tmp_path / "missing-bundle",
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "deps" / "waveshare_epd" / "epd7in3e.py").is_file()


def test_readme_has_project_status_badges() -> None:
    readme = _read("README.md")
    for badge in (
        "github/actions/workflow/status/ujjaldey/Ukukhumbula/ci.yml?branch=develop&label=build",
        "github/actions/workflow/status/ujjaldey/Ukukhumbula/release.yml?label=release%20build",
        "badge/tests-244%20passed-brightgreen",
        "github/v/release/ujjaldey/Ukukhumbula",
        "github/downloads/ujjaldey/Ukukhumbula/total",
        "badge/Python-3.14",
        "badge/Raspberry%20Pi-64--bit",
        "badge/Raspberry%20Pi%20OS-64--bit",
        "badge/Waveshare-e--Paper",
        "badge/SQLite-3",
        "badge/code%20style-ruff",
        "badge/License-Personal%20Use%20(Non--Commercial)",
    ):
        assert badge in readme


def test_ci_runs_lint_and_tests_for_every_commit() -> None:
    ci = _read(".github/workflows/ci.yml")
    assert "push:" in ci and "pull_request:" in ci
    assert "uv run ruff check . && uv run ruff format --check ." in ci
    assert "uv run pytest -q" in ci
    assert 'UV_PYTHON: "3.14"' in ci
    assert "matrix:" not in ci


def test_release_workflow_builds_wheel_and_rpi_zip_on_release_branch() -> None:
    release = _read(".github/workflows/release.yml")
    assert 'branches: ["release/**"]' in release
    assert "push:" in release and "pull_request:" in release
    assert "permissions:" in release and "contents: write" in release
    assert "fetch-depth: 0" in release
    assert "paulhatch/semantic-version@v6.0.2" in release
    assert "version_from_branch: true" in release
    assert 'tag_prefix: ""' in release
    assert "RELEASE_VERSION: ${{ steps.semantic_version.outputs.version }}" in release
    assert "uv build --wheel" not in release  # delegated to scripts/package_release.sh
    assert "scripts/package_release.sh" in release
    assert "dist/ukukhumbula-*.whl" in release
    assert "dist/memorias3-*-rpi.zip" in release
    assert "actions/upload-artifact@v4" in release
    assert "gh release create" in release
    assert "https://github.com/ujjaldey/Ukukhumbula/releases/download/${RELEASE_TAG}/" in release
    assert "https://github.com/ujjaldey/Ukukhumbula/commits/${RELEASE_TAG}" in release
    assert "\\${GITHUB_REPOSITORY}" not in release
    assert "\\${{ github.repository }}" not in release
    assert "memorias3-rpi-package-${{ steps.semantic_version.outputs.version }}" in release
    assert "Full instructions are in \\`README.md\\` inside the zip." in release
    assert "also \\`USER_GUIDE.md\\` in the repository" not in release
    assert "cd -" in release and "cd ~" not in release
    assert "default: \\`epd7in3e\\`, 800×480" in release


def test_package_script_builds_wheel_and_zip_layout() -> None:
    script = _read("scripts/package_release.sh")
    assert "uv build --wheel" in script
    assert "memorias3-rpi" in script
    assert 'zip -qr "$ZIP" .' in script
    assert 'cp "$ROOT/packaging/memorias3-installer" "$STAGE/memorias3-installer"' in script
    assert 'cp "$ROOT/packaging/memorias3"' in script
    assert 'cp "$ROOT/config.ini"' in script
    assert 'cp -R "$ROOT/packaging/waveshare_epd" "$STAGE/waveshare_epd"' in script
    assert (ROOT / "packaging/waveshare_epd/epdconfig.py").is_file()
    assert (ROOT / "packaging/waveshare_epd/epd7in3e.py").is_file()
    assert (ROOT / "packaging/waveshare_epd/epd5in65f.py").is_file()
    assert 'cp "$ROOT/USER_GUIDE.md" "$STAGE/README.md"' in script
    assert 'cp "$ROOT/LICENSE" "$STAGE/LICENSE"' in script
    assert (
        'cp "$ROOT/packaging/scripts/memorias3-uploader" "$STAGE/scripts/memorias3-uploader"'
        in script
    )
    assert (
        'cp "$ROOT/packaging/scripts/memorias3-uninstaller" "$STAGE/scripts/memorias3-uninstaller"'
        in script
    )
    assert 'RELEASE_VERSION="${RELEASE_VERSION:-${VERSION:-}}"' in script
    assert 'basename "$WHEEL"' in script
    wheel = _read("pyproject.toml")
    assert "[tool.hatch.build.targets.wheel.force-include]" in wheel
    assert '"assets/fonts" = "ukukhumbula/assets/fonts"' in wheel


def test_user_guide_is_packaged_and_has_service_commands() -> None:
    guide = _read("USER_GUIDE.md")
    license_text = _read("LICENSE")
    assert "Personal Use License (Non-Commercial)" in license_text
    assert "Commercial use of any kind" in license_text
    assert "commercial use is prohibited" in guide.lower()
    assert "cd /tmp/memorias3-installer\nbash memorias3-installer\ncd -" in guide
    assert "unzip memorias3-0.0.6-rpi.zip -d /tmp/memorias3-installer" in guide
    assert "/tmp/memorias3-rpi.zip" not in guide
    assert "cd ~" not in guide
    assert "Extracted installer folder is your current directory" not in guide
    assert "cd -\nrm -rf /tmp/memorias3-installer memorias3-0.0.6-rpi.zip" in guide
    assert (
        "If `/tmp/memorias3-installer` still exists after installation, you can safely delete it"
    ) in guide
    assert "releases/latest" in guide and "browser_download_url" in guide
    assert "repository is private" not in guide and "GH_TOKEN" not in guide
    assert "~/memorias3 -> /opt/memorias3" in guide
    assert "memorias3 start" in guide
    assert "memorias3 stop" in guide
    assert "memorias3 restart" in guide
    assert "memorias3 status" in guide
    assert "memorias3 logs" in guide
    assert "/opt/memorias3/config.ini" in guide
    assert "Readme" not in guide
    assert (ROOT / "README.md").read_text(encoding="utf-8") != guide


def test_pi_installer_prompts_display_installs_service_and_commands() -> None:
    installer = _read("packaging/memorias3-installer")
    assert "read -rp" in installer
    assert "epd5in65f" in installer and "epd7in5_V2" in installer
    assert 'DRIVER="epd7in3e"; WIDTH=800; HEIGHT=480' in installer
    assert "Select your Waveshare e-Paper display type:" in installer
    assert "1) 7.3inch e-Paper (E)" in installer and "[default]" in installer
    assert 'prompt "Waveshare driver module name" "$DEFAULT_DRIVER" DRIVER' in installer
    assert 'prompt "Panel width in pixels" "$DEFAULT_WIDTH" WIDTH' in installer
    assert 'prompt "Panel height in pixels" "$DEFAULT_HEIGHT" HEIGHT' in installer
    assert "blank = auto: $(hostname).local" in installer
    assert 'prompt "Enable heartbeat status LED? (y/n)" "$DEFAULT_HEARTBEAT_ANSWER"' in installer
    assert "python3-venv" in installer and "python3-gpiozero" in installer
    assert "pillow-heif" in installer and "rawpy" in installer
    assert "qrcode" in installer
    assert "raw.githubusercontent.com/waveshareteam/e-Paper" in installer
    assert "cdn.jsdelivr.net/gh/waveshareteam/e-Paper" in installer
    assert "bundled_dir=" in installer
    assert "epdconfig.py" in installer
    assert "waveshare/e-Paper.git" not in installer
    assert "pip install" in installer and "ukukhumbula-*.whl" in installer
    assert "--quiet" not in installer
    assert "PIP_CONFIG_FILE=/dev/null" in installer
    assert "--index-url https://pypi.org/simple" in installer
    assert "--only-binary=:all:" in installer
    assert "requires Raspberry Pi OS 64-bit (aarch64)" in installer
    assert "aarch64|arm64" in installer
    assert 'PILLOW_HEIF_VERSION="${PILLOW_HEIF_VERSION:-1.8.1}"' in installer
    assert 'RAWPY_VERSION="${RAWPY_VERSION:-0.28.0}"' in installer
    assert "GIT_TERMINAL_PROMPT=0" not in installer
    assert "ukukhumbula.init_library" in installer
    assert "/etc/systemd/system/$SERVICE_NAME" in installer
    assert "systemctl enable" in installer and "systemctl restart" in installer
    assert "AmbientCapabilities=CAP_NET_BIND_SERVICE" in installer
    assert 'getent hosts "$HOST_NAME"' in installer
    assert "127.0.1.1" in installer and "/etc/hosts" in installer
    assert "CapabilityBoundingSet" not in installer
    assert 'rm -f "/etc/systemd/system/$SERVICE_NAME.d/port80.conf"' in installer
    assert 'systemctl is-active "$SERVICE_NAME" >/dev/null 2>&1' in installer
    assert 'sudo systemctl stop "$SERVICE_NAME"' in installer
    assert installer.index("Stopping running $SERVICE_NAME") < installer.index(
        "Display verification"
    )
    assert "Existing config.ini found; values pre-filled as defaults" in installer
    assert "Updated existing $INSTALL_DIR/config.ini from your choices" in installer
    assert 'DEFAULT_DRIVER="epd7in3e"' in installer
    assert 'DEFAULT_WEB_PORT="80"' in installer
    assert 'DEFAULT_HEARTBEAT_ANSWER="Y"' in installer
    assert 'rm -rf -- "$EXTRACT_DIR"' in installer
    assert 'CURRENT_DIR="$(pwd -P' in installer
    assert "Extracted installer folder is your current directory; keeping it" in installer
    assert "cd - && rm -rf /tmp/memorias3-installer" in installer
    assert "memorias3-%s-rpi.zip" in installer
    assert "cd ~" not in installer
    assert "/tmp/memorias3-rpi.zip" not in installer
    assert 'run_as_user ln -sfn "$INSTALL_DIR" "$LINK_PATH"' in installer
    assert 'LINK_PATH="$RUN_HOME/memorias3"' in installer
    assert "version.txt" in installer and 'WHEELS_DIR="$INSTALL_DIR/wheels"' in installer
    assert 'cp -f "$SCRIPT_DIR/README.md" "$INSTALL_DIR/README.md"' in installer
    assert 'cp -f "$SCRIPT_DIR/LICENSE" "$INSTALL_DIR/LICENSE"' in installer
    assert "/usr/local/bin/memorias3-installer" in installer
    assert "/usr/local/bin/memorias3-uploader" in installer
    assert "/usr/local/bin/memorias3-uninstaller" in installer
    assert (
        "Commands installed in /usr/local/bin "
        "(memorias3-installer | memorias3-uploader | memorias3-uninstaller)" in installer
    )
    assert 'INSTALLER_SRC="$SCRIPT_DIR/memorias3-installer"' in installer
    assert 'sudo rm -rf "$INSTALL_DIR/scripts" /usr/local/lib/memorias3' in installer
    assert 'find "$INSTALL_DIR/wheels"' in installer
    assert 'rm -rf "$INSTALL_DIR/scripts"' in installer
    upload_script = _read("packaging/scripts/memorias3-uploader")
    assert "ukukhumbula.upload" in upload_script and "UKK_CONFIG" in upload_script
    upload_py = _read("src/ukukhumbula/upload.py")
    assert "class _UploaderTui" in upload_py
    assert "BOX_WIDTH = 116" in upload_py
    assert "progress=tui.progress if tui else None" in upload_py
    assert "MEMORIAS3_DIR:-/opt/memorias3" in upload_script
    uninstall_script = _read("packaging/scripts/memorias3-uninstaller")
    assert "memorias3 uninstall" in uninstall_script
    assert "force-reinstall" in installer
    assert "install_python_deps" in installer
    assert "install_waveshare_driver" in installer
    assert 'install_python_deps\ninstall_waveshare_driver "$DRIVER"' in installer
    assert "waveshare_driver_ready" in installer
    assert "install_driver_files" in installer
    assert "Administrator privileges are required" in installer
    assert "sudo -v" in installer
    assert "start_sudo_keepalive" in installer and "stop_sudo_keepalive" in installer
    assert installer.index("sudo -v") < installer.index("if [[ -t 1 && -t 0")
    assert "tui_stop_ticker\n  tui_lock\n  tui_clear" in installer
    assert 'kill -9 "$pid"' in installer
    assert 'for candidate in "$SCRIPT_DIR/waveshare_epd" "$WHEELS_DIR/waveshare_epd"' in installer
    assert (
        'expected = os.path.realpath(os.path.join(os.environ["PYTHONPATH"], "waveshare_epd"))'
        in installer
    )
    assert "module_file.startswith(expected + os.sep)" in installer
    assert "cannot import waveshare_epd.{driver}" in installer
    assert "Available commands" in installer
    for command_name in (
        "memorias3 start",
        "memorias3 stop",
        "memorias3 restart",
        "memorias3 status",
        "memorias3 logs",
        "memorias3 enable",
        "memorias3 disable",
        "memorias3-uploader",
        "memorias3-uninstaller",
        "memorias3-installer",
    ):
        assert command_name in installer
    assert "show_progress" in installer
    assert "TUI_ACTIVE" in installer and "tui_draw" in installer
    assert "TUI_BOX_WIDTH=116" in installer
    assert "RUN_LOG" in installer and "tui_cleanup" in installer
    assert "dpkg -s" in installer and "MISSING_APT" in installer
    for variable in (
        "COLOR_MODE",
        "WEB_HOST",
        "WEB_PORT",
        "WEB_HOSTNAME",
        "HEARTBEAT_PIN",
        "PHOTOS_DIR",
        "DB_PATH",
    ):
        assert variable in installer
    assert 'prompt "Waveshare driver module name" "$DEFAULT_DRIVER" DRIVER' in installer
    assert 'prompt "Panel width in pixels" "$DEFAULT_WIDTH" WIDTH' in installer
    assert 'prompt "Panel height in pixels" "$DEFAULT_HEIGHT" HEIGHT' in installer
    assert "blank = auto: $(hostname).local" in installer
    assert 'prompt "Enable heartbeat status LED? (y/n)" "$DEFAULT_HEARTBEAT_ANSWER"' in installer
    assert "python3-venv" in installer and "python3-gpiozero" in installer
    assert "ca-certificates" in installer
    assert "git" not in installer.split("APT_PACKAGES=(")[1].split(")")[0]
    deps = _read("scripts/rpi/install-deps.sh")
    assert "raw.githubusercontent.com/waveshareteam/e-Paper" in deps
    assert "waveshare/e-Paper.git" not in deps
    assert "PIP_CONFIG_FILE=/dev/null" in deps
    assert "--only-binary=:all:" in deps
    assert "requires Raspberry Pi OS 64-bit (aarch64)" in deps
    assert 'rm -rf -- "$EXTRACT_DIR"' in installer
    assert "install -m 0755" in installer and "/usr/local/bin/memorias3" in installer

    command = _read("packaging/memorias3")
    for action in ("start)", "stop)", "restart)", "status)", "uninstall)"):
        assert action in command
    assert "Delete config, data, photos and logs as well? [y/N]" in command
    assert "Memorias3 Uninstaller" in command
    assert "U_BOX_WIDTH=116" in command and "U_BORDER_WIDTH=118" in command
    assert "u_draw" in command
    assert "memorias3.service" in command
    assert "--purge" in command
    assert "Preserved" in command and "config.ini, photos/, data/ and logs/" in command
    assert "rm -f /etc/sudoers.d/memorias3" in command


def test_dev_service_uses_memorias3_name() -> None:
    unit = _read("deploy/memorias3.service")
    assert "Memorias3" in unit and "Type=simple" in unit and "WantedBy=multi-user.target" in unit
    assert "AmbientCapabilities=CAP_NET_BIND_SERVICE" in unit
    assert "CapabilityBoundingSet" not in unit
    assert not (ROOT / "deploy/ukukhumbula.service").exists()
    install_service = _read("scripts/rpi/install-service.sh")
    assert 'rm -f "/etc/systemd/system/memorias3.service.d/port80.conf"' in install_service
    assert "deploy/memorias3.service" in install_service
    assert "/etc/systemd/system/memorias3.service" in install_service
    remote = _read("scripts/remote.sh")
    assert "systemctl restart memorias3" in remote and "systemctl stop memorias3" in remote
