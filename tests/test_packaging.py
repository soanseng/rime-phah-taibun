import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml


def read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


def read_prefix(path: str, lines: int = 10) -> str:
    with Path(path).open(encoding="utf-8") as handle:
        return "".join(next(handle, "") for _ in range(lines))


def test_windows_inno_setup_runs_existing_powershell_installer():
    iss = read("packaging/windows/phah-taibun.iss")
    installer = read("install_windows.ps1")

    assert "寫台文 Siá Tâi-bûn" in iss
    assert "install_windows.ps1" in iss
    assert "powershell.exe" in iss
    assert "-ExecutionPolicy Bypass" in iss
    assert "PHAH_TAIBUN_PROJECT_ROOT" in iss
    assert "PrivilegesRequired=lowest" in iss
    assert "DefaultDirName={localappdata}\\Phah Tai-bun" in iss
    assert "Exec(" in iss
    assert "ewWaitUntilTerminated" in iss
    assert "ResultCode <> 0" in iss
    assert "RaiseException" in iss
    assert "postinstall" not in iss
    assert "$env:PHAH_TAIBUN_PROJECT_ROOT" in installer
    assert "$ProjectRoot" in installer
    assert "Copy-OrDownload" in installer
    assert 'Copy-OrDownload -SourcePath "schema/default.custom.yaml" -DestinationPath $defaultCustom' in installer


def test_windows_installer_tracks_latest_release_and_skips_existing_liur_files():
    """One-liner installs the newest GitHub release; liur reruns skip unchanged files."""
    installer = read("install_windows.ps1")

    assert "releases/latest" in installer
    assert "tag_name" in installer
    assert '$RELEASE_VERSION = "1.2.4"' in installer
    assert "安裝版本\uff1av$RELEASE_VERSION" in installer
    assert "$liurSizes" in installer
    assert ".Length -eq $liurSizes[$file]" in installer
    assert "[已安裝]" in installer


def test_windows_installer_downloads_versioned_files_without_source_archive():
    """One-liner fetches only required files from the selected release tag."""
    installer = read("install_windows.ps1")

    assert '$GITHUB_REPO = "soanseng/rime-phah-taibun"' in installer
    assert "git/trees/v$RELEASE_VERSION`?recursive=1" in installer
    assert '$GITHUB_RAW = "https://raw.githubusercontent.com/$GITHUB_REPO/v$RELEASE_VERSION"' in installer
    assert "Invoke-WebRequest -Uri $uri -OutFile $DestinationPath -TimeoutSec 180" in installer
    assert "PhahTaiBun-source.zip" not in installer


def test_windows_installer_appends_schema_without_utf16_rewrite():
    """Existing Rime schema_list must stay; PS 5.1 Add-Content would UTF-16-corrupt it."""
    installer = read("install_windows.ps1")
    assert "UTF8Encoding $false" in installer
    assert "Add-Content" not in installer
    assert "Set-Content" not in installer
    assert "schema_list/@next" in installer
    assert "不會因此取代" in installer or "保留既有方案" in installer
    assert "$needRegister = $true" in installer
    assert "schema_list/@next:`n        schema: phah_taibun" in installer
    assert "default.custom.yaml.bak" in installer


def test_windows_packaged_installer_hides_powershell_and_survives_deploy_fail():
    """GUI setup must not flash a console; deploy fail is manual 重新部署 like rime-liur."""
    iss = read("packaging/windows/phah-taibun.iss")
    installer = read("install_windows.ps1")
    homepage = read("docs/index.html")

    assert "SW_HIDE" in iss
    assert "SW_SHOW" not in iss
    assert "-WindowStyle Hidden" in iss
    assert "USE_LOCAL_PAYLOAD" in installer
    assert "if ($USE_LOCAL_PAYLOAD)" in installer
    assert "右鍵工作列小狼毫圖示" in installer
    windows_panel = homepage.split('id="panel-windows"', 1)[1].split('id="panel-macos"', 1)[0]
    assert "install_windows.ps1" in windows_panel
    assert "irm " in windows_panel
    assert "| iex" in windows_panel


def test_windows_setup_ships_emoji_data_for_local_payload():
    """The exe runs install_windows.ps1 in local-payload mode, which copies
    {app}\\opencc; without it `e and emoji candidates silently vanish."""
    iss = read("packaging/windows/phah-taibun.iss")
    assert 'Source: "opencc\\*"; DestDir: "{app}\\opencc"' in iss


def test_windows_setup_installs_pinned_verified_weasel_when_missing():
    """New users get Weasel in the same setup run; the bundled binary is the
    exact SHA-256-verified upstream release, with its GPL notice shipped."""
    iss = read("packaging/windows/phah-taibun.iss")
    workflow = read(".github/workflows/windows.yml")

    iss_version = re.search(r'#define WeaselVersion "([\d.]+)"', iss).group(1)
    ci_version = re.search(r'WEASEL_VERSION: "([\d.]+)"', workflow).group(1)
    assert iss_version == ci_version
    assert f'#define WeaselInstaller "weasel-{iss_version}.0-installer.exe"' in iss
    assert "Get-FileHash -Algorithm SHA256" in workflow
    assert "$env:WEASEL_SHA256" in workflow
    assert "RegKeyExists(HKLM32, 'SOFTWARE\\Rime\\Weasel')" in iss
    assert "ShellExec('runas'" in iss and "'/S /T'" in iss
    # Weasel first, then the 寫台文 payload that needs WeaselDeployer.
    post = iss.split("ssPostInstall", 1)[1]
    assert post.index("InstallWeaselIfMissing();") < post.index("RunPhahTaiBunInstaller();")
    assert "WEASEL-SOURCE.txt" in iss and "weasel-LICENSE.txt" in iss
    assert iss_version in read("packaging/windows/WEASEL-SOURCE.txt")


def test_windows_setup_failure_points_to_install_log():
    """PowerShell runs hidden, so its remediation text must land in a log the
    error dialog names."""
    iss = read("packaging/windows/phah-taibun.iss")
    assert "Start-Transcript -Path (Join-Path $app ''install.log'')" in iss
    assert "ExpandConstant('{app}\\install.log')" in iss


def test_windows_weasel_detection_ignores_leftover_rime_user_dir():
    """%APPDATA%\\Rime alone (leftover or another front-end) must not pass the
    Weasel check, or the failure surfaces only at the deploy step."""
    installer = read("install_windows.ps1")
    step0 = installer.split("# Step 0: 偵測小狼毫", 1)[1].split("if (-not $weaselExists)", 1)[0]
    assert "Test-Path $RIME_DIR" not in step0
    assert "$WEASEL_DIR" in step0 and "$WEASEL_DIR_ALT" in step0


def test_windows_installer_is_bom_free_and_iex_safe():
    """A BOM breaks `irm ... | iex`: iex glues the BOM onto the first token, so a
    top-level param()/comment fails to parse (reproduced verbatim on a Windows report:
    "At line:6 char:28 ... $ProjectRoot = \"\","). Keep the script BOM-free and free of
    a top-level param(); parameters travel via env vars or $args instead."""
    raw = Path("install_windows.ps1").read_bytes()
    text = raw.decode("utf-8")

    assert not raw.startswith(b"\xef\xbb\xbf"), "a BOM would break `irm ... | iex`"
    assert not any(line.startswith("param(") for line in text.splitlines())
    assert "$env:PHAH_TAIBUN_PROJECT_ROOT" in text
    assert "$env:PHAH_TAIBUN_SCHEMAS" in text
    # packaged installer must read the BOM-less file as UTF-8 and iex it, not -File it
    iss = read("packaging/windows/phah-taibun.iss")
    assert "iex ([System.IO.File]::ReadAllText(" in iss
    assert "PHAH_TAIBUN_PROJECT_ROOT" in iss


def test_windows_installer_parses_as_iex_payload():
    """Drive the real `irm | iex` parse path: ReadAllText(UTF8) then create a scriptblock."""
    pwsh = shutil.which("pwsh")
    if pwsh is None:
        pytest.skip("pwsh not available to verify the iex parse path")

    code = (
        "$src = [System.IO.File]::ReadAllText('install_windows.ps1', [System.Text.Encoding]::UTF8);"
        "try { [void][scriptblock]::Create($src); 'PARSE-OK' }"
        "catch { 'PARSE-FAIL: ' + $_.Exception.Message }"
    )
    out = subprocess.run([pwsh, "-NoProfile", "-Command", code], capture_output=True, text=True, cwd=".")
    assert "PARSE-OK" in out.stdout, out.stdout + out.stderr


def _run_linux_installer_without_rime(tmp_path: Path, *args: str) -> subprocess.CompletedProcess:
    """Run the real Linux installer with no fcitx5/ibus on PATH: it prints its banner, then stops."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "dirname", "git", "sed", "head"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": str(bin_dir), "HOME": str(home), "TMPDIR": str(tmp_path)}
    return subprocess.run(
        [str(bin_dir / "bash"), "scripts/install_linux.sh", *args],
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
        cwd=".",
    )


def test_linux_installer_prints_git_version_of_checkout(tmp_path):
    """A checkout ahead of the last tag must say so (v0.12.0-27-g…), so users can tell it is newer."""
    if shutil.which("git") is None or not Path(".git").exists():
        pytest.skip("needs a git checkout")
    expected = subprocess.run(["git", "describe", "--tags"], capture_output=True, text=True, check=True).stdout.strip()

    out = _run_linux_installer_without_rime(tmp_path)

    assert f"安裝版本\uff1a{expected}" in out.stdout, out.stdout + out.stderr


def test_linux_installer_prints_schema_version_without_git(tmp_path):
    """Staged bundles have no .git: the version comes from the shipped schema."""
    staged = tmp_path / "staged"
    (staged / "schema").mkdir(parents=True)
    (staged / "lua").mkdir()
    shutil.copy("schema/phah_taibun.schema.yaml", staged / "schema")
    version = re.search(r'version: "([\d.]+)"', read_prefix("schema/phah_taibun.schema.yaml")).group(1)

    out = _run_linux_installer_without_rime(tmp_path, "--project-root", str(staged))

    assert f"安裝版本\uff1av{version}" in out.stdout, out.stdout + out.stderr


def test_release_payload_excludes_unused_standalone_reverse_dictionary():
    assert not Path("schema/phah_taibun_reverse.dict.yaml").exists()
    assert "phah_taibun_reverse.dict.yaml" not in read("scripts/build_all.py")
    assert "phah_taibun_reverse.dict.yaml" not in read("scripts/install_linux.sh")
    assert "phah_taibun_reverse.dict.yaml" not in read("scripts/install_macos.sh")
    assert "phah_taibun_reverse.dict.yaml" not in read("install_windows.ps1")


def test_macos_pkg_builder_uses_existing_macos_installer():
    build = read("packaging/macos/build-pkg.sh")
    postinstall = read("packaging/macos/scripts/postinstall")

    assert "pkgbuild" in build
    assert "productbuild" in build
    assert "install_macos.sh" in postinstall
    assert "--project-root" in postinstall
    assert "/dev/console" in postinstall
    assert "sudo -u" in postinstall
    installer = read("scripts/install_macos.sh")
    assert "--project-root" in installer
    assert "git/trees/v$RELEASE_VERSION?recursive=1" in installer
    assert "raw.githubusercontent.com/$GITHUB_REPO/v$RELEASE_VERSION" in installer
    assert 'actual_size" != "$size"' in installer
    assert "mktemp -d" in installer
    assert "trap cleanup EXIT" in installer
    assert "PhahTaiBun-source.zip" not in installer
    assert "PHAH_TAIBUN_ARCHIVE_URL" not in installer


def test_installers_fail_loudly_when_rime_deployment_fails():
    linux = read("scripts/install_linux.sh")
    macos = read("scripts/install_macos.sh")
    windows = read("install_windows.ps1")

    assert 'rime_deployer --build "$RIME_DIR" 2>/dev/null || true' not in linux
    assert "fcitx5-remote -r 2>/dev/null || true" not in linux
    assert "ibus restart 2>/dev/null || true" not in linux
    assert "部署失敗" in linux
    assert "if ! open -a Squirrel" in macos
    assert "部署失敗" in macos
    assert "WeaselDeployer.exe" in windows
    # ShellExecute 會佇命令列尾溜加空格, 小狼毫 ê "/deploy" 比對就落空 (開方案視窗卡 tiâu)
    assert "UseShellExecute = $false" in windows and '-ArgumentList "/deploy"' not in windows
    assert "ExitCode" in windows
    assert "部署失敗" in windows


def test_remote_installer_assets_are_versioned_and_sha256_verified():
    linux = read("scripts/install_linux.sh")
    macos = read("scripts/install_macos.sh")
    windows = read("install_windows.ps1")
    workflow = read(".github/workflows/release.yml")

    assert "/ButTaiwan/iansui/main/" not in linux
    assert "/ButTaiwan/iansui/main/" not in macos
    assert "/ButTaiwan/iansui/main/" not in windows
    assert "7f1aa62e9dcbf40d0ce41a5d3f1e5ea602e66c295778ac6fefb6b84d8ed08bd5" in linux
    assert "7f1aa62e9dcbf40d0ce41a5d3f1e5ea602e66c295778ac6fefb6b84d8ed08bd5" in macos
    assert "7f1aa62e9dcbf40d0ce41a5d3f1e5ea602e66c295778ac6fefb6b84d8ed08bd5" in windows
    assert "sha256sum" in linux
    assert "shasum -a 256" in macos
    assert "Get-FileHash" in windows
    assert "raw.githubusercontent.com/$GITHUB_REPO/v$RELEASE_VERSION" in windows
    assert "PhahTaiBun-source.zip" in workflow
    assert "SHA256SUMS" in workflow
    resources = read("scripts/download_resources.sh")
    assert "git clone --depth 1" not in resources
    assert 'git -C "$dest" fetch -q --depth 1 origin "$revision"' in resources
    assert ".source-revision" in resources
    assert "download_verified" in resources


def test_installers_upgrade_existing_default_custom_with_save_options():
    """Re-running an installer on an old default.custom.yaml must add save_options.

    Existing users' files already contain phah_taibun, so the schema
    registration step skips them; the installer must still add the
    poj_mode/full_romanization save_options lines or the romanization choice
    keeps resetting on every new session.
    """
    for installer in (
        read("scripts/install_linux.sh"),
        read("scripts/install_macos.sh"),
        read("install_windows.ps1"),
    ):
        assert "poj_mode" in installer
        assert "full_romanization" in installer
        assert "switcher/save_options" in installer


def test_shell_installers_match_windows_feature_set():
    """Linux/macOS installers mirror the Windows feature set: menu, backup, normalizer, liur."""
    for name in ("scripts/install_linux.sh", "scripts/install_macos.sh"):
        s = read(name)

        assert "installer_ask_what_to_install" in s, name
        assert "PHAH_TAIBUN_SCHEMAS" in s, name
        assert "請選擇要安裝的輸入方案" in s, name
        assert "installer_backup_default_custom" in s, name
        assert "default.custom.yaml.backup-" in s, name
        assert "installer_normalize_default_custom" in s, name
        assert "installer_install_liur" in s, name
        assert "installer_fetch_if_changed" in s, name
        assert "[已安裝]" in s, name
        assert "liu_w2c_sorter" in s, name
        assert "維持原格式" in s, name
        assert "installer_keep_which_prompt" in s, name
        assert "installer_bopomofo_prompt" in s, name
        assert "NEED_REGISTER=false" in s, name


def test_installers_ship_and_register_the_telex_schema():
    """寫台文(Telex) must be shipped and registered like the main schema.

    Existing users' default.custom.yaml already contains phah_taibun, so the
    main registration step skips; each installer needs its own append step for
    phah_taibun_telex (Step 2.55) or upgrades never expose the new schema.
    """
    linux = read("scripts/install_linux.sh")
    macos = read("scripts/install_macos.sh")
    windows = read("install_windows.ps1")

    assert '"phah_taibun_telex.schema.yaml"' in linux
    assert '"phah_taibun_telex.schema.yaml"' in macos
    # Windows ships every schema/*.yaml via glob; assert registration instead.
    assert "已將 phah_taibun_telex 追加到 default.custom.yaml" in linux
    assert "已將 phah_taibun_telex 追加到 default.custom.yaml" in macos
    assert "已將 phah_taibun_telex 追加到 default.custom.yaml" in windows


def test_installers_ship_and_register_the_fluency_variant():
    """連打變體 phah_taibun_fluency 隨三平台安裝器出貨並補註冊(桌面整句連打保留).

    主案換 express_editor(A-d 點候選直接上屏)後, 連打工作流由變體保留;
    既有安裝的 default.custom.yaml 需靠各安裝器的補註冊步驟(Step 2.56/2.55b)
    才看得到新方案。
    """
    linux = read("scripts/install_linux.sh")
    macos = read("scripts/install_macos.sh")
    windows = read("install_windows.ps1")

    assert '"phah_taibun_fluency.schema.yaml"' in linux
    assert '"phah_taibun_fluency.schema.yaml"' in macos
    # Windows ships every schema/*.yaml via glob; assert registration instead.
    assert "已將 phah_taibun_fluency 追加到 default.custom.yaml" in linux
    assert "已將 phah_taibun_fluency 追加到 default.custom.yaml" in macos
    assert "已將 phah_taibun_fluency 追加到 default.custom.yaml" in windows


def test_release_version_is_consistent_across_runtime_and_packaging_metadata():
    version = "1.2.4"

    assert f'version = "{version}"' in read("pyproject.toml")
    assert f'version: "{version}"' in read_prefix("schema/phah_taibun.schema.yaml")
    assert f'version: "{version}"' in read_prefix("schema/phah_taibun.dict.yaml")
    assert f'version: "{version}"' in read("scripts/convert_chhoetaigi.py")
    assert f'RELEASE_VERSION="{version}"' in read("scripts/install_macos.sh")
    assert f'$RELEASE_VERSION = "{version}"' in read("install_windows.ps1")
    assert f'VERSION="${{PHAH_TAIBUN_VERSION:-{version}}}"' in read("packaging/macos/build-pkg.sh")
    assert f'#define MyAppVersion "{version}"' in read("packaging/windows/phah-taibun.iss")


def test_source_and_windows_packages_ship_project_license():
    """MIT code + CC data terms must travel with the source zip and the Windows exe (R-06)."""
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    source_archive = "\n".join(step.get("run", "") for step in workflow["jobs"]["package-source"]["steps"])
    iss = read("packaging/windows/phah-taibun.iss")

    assert " LICENSE " in source_archive
    assert 'Source: "LICENSE"; DestDir: "{app}\\licenses"' in iss
    assert 'cp "$ROOT/LICENSE"' in read("packaging/macos/build-pkg.sh")


def test_release_requires_tag_to_match_repo_version_and_publishes_only_after_verification():
    """R-07 / R-16: a tag that disagrees with pyproject must fail before anything ships, and the
    release stays a draft until the downloaded assets verified against SHA256SUMS."""
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    verify_steps = workflow["jobs"]["verify"]["steps"]
    tag_step = next(step for step in verify_steps if "pyproject.toml" in step.get("run", ""))
    assert "GITHUB_REF_NAME" in tag_step["run"]
    assert tag_step is verify_steps[1], "the tag check must run before anything expensive"

    jobs = workflow["jobs"]
    create = next(step for step in jobs["release"]["steps"] if step.get("id") == "create")
    assert create["with"]["draft"] is True
    assert "SHA256SUMS" in create["with"]["files"], "checksums must be attached before publication"
    assert jobs["verify-download"]["needs"] == "release"
    assert set(jobs["publish"]["needs"]) == {"release", "verify-download"}
    assert "draft=false" in jobs["publish"]["steps"][0]["run"]
    assert workflow["permissions"] == {"contents": "read"}, "write permission belongs to the release jobs only"
    for job in ("release", "verify-download", "publish"):
        assert jobs[job]["permissions"] == {"contents": "write"}, job


def test_release_attaches_browser_extension_zips_under_stable_names_with_checksums():
    """The website links releases/latest/download/phah-taibun-{chrome,firefox}.zip: the names
    must not carry the version, and SHA256SUMS must cover them like every other asset."""
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    jobs = workflow["jobs"]
    assert "package-extension" in jobs["release"]["needs"]
    create = next(step for step in jobs["release"]["steps"] if step.get("id") == "create")
    sums = next(step["run"] for step in jobs["release"]["steps"] if "SHA256SUMS" in step.get("run", ""))
    for name in ("phah-taibun-chrome.zip", "phah-taibun-firefox.zip"):
        assert f"/{name}\n" in create["with"]["files"], name
        assert name in sums.split("> SHA256SUMS")[0].splitlines()[-1], name
    site = read("docs/index.html")
    for name in ("phah-taibun-chrome.zip", "phah-taibun-firefox.zip"):
        assert f"rime-phah-taibun/releases/latest/download/{name}" in site, name


def test_tag_version_check_logic_accepts_prerelease_suffix_and_rejects_other_versions():
    """Run the workflow's own shell snippet against tags."""
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    steps = workflow["jobs"]["verify"]["steps"]
    snippet = next(step["run"] for step in steps if "pyproject.toml" in step.get("run", ""))
    version = re.search(r'^version = "([^"]+)"', read("pyproject.toml"), re.M).group(1)

    def run(tag: str) -> int:
        env = {**os.environ, "GITHUB_REF_NAME": tag}
        return subprocess.run(["bash", "-c", snippet], env=env, capture_output=True, cwd=".").returncode

    assert run(f"v{version}") == 0
    assert run(f"v{version}-beta.2") == 0
    assert run("v99.0.0") != 0


def test_ci_workflow_runs_the_verification_gate_on_push_and_pull_request():
    ci = yaml.safe_load(read(".github/workflows/ci.yml"))
    triggers = ci[True]  # PyYAML reads the key `on` as True
    assert "push" in triggers and "pull_request" in triggers
    commands = "\n".join(step.get("run", "") for step in ci["jobs"]["verify"]["steps"])
    for needle in ("uv run pytest", "uv run ruff check", "luac5.4 -p", "bash -n"):
        assert needle in commands, needle


SHELL_INSTALLERS = ("scripts/install_linux.sh", "scripts/install_macos.sh")
NEXT_FORM_YAML = "patch:\n  schema_list/@next:\n    schema: phah_taibun\n  menu/page_size: 7\n"


def _installer_functions(script: str) -> str:
    """The advanced-feature block shared (byte for byte) by the Linux and macOS installers."""
    text = read(script)
    return text[text.index("INSTALLER_IS_INTERACTIVE=false") : text.index("# ---- 進階功能區塊結束 ----")]


def _run_installer_function(
    tmp_path: Path, script: str, yaml_text: str, call: str, *, answer: str = ""
) -> tuple[str, str]:
    """Source the real installer functions against a scratch Rime dir; returns (file text, stdout)."""
    rime = tmp_path / "rime"
    rime.mkdir(exist_ok=True)
    dc = rime / "default.custom.yaml"
    dc.write_text(yaml_text, encoding="utf-8")
    harness = (
        'RED=""; GREEN=""; YELLOW=""; NC=""\n'
        f'RIME_DIR="{rime}"\n'
        f"{_installer_functions(script)}\n"
        "INSTALLER_IS_INTERACTIVE=true; INSTALL_PHAH=true; INSTALL_LIUR=false\n"
        f"{call}\n"
    )
    out = subprocess.run(["bash", "-c", harness], input=answer, capture_output=True, text=True, check=True)
    return dc.read_text(encoding="utf-8"), out.stdout


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_registering_a_schema_never_adds_a_second_patch_key(tmp_path, script):
    """R-01: a second `patch:` key made Rime ignore the whole default.custom.yaml."""
    shipped = read("schema/default.custom.yaml")
    text, _ = _run_installer_function(tmp_path, script, shipped, "installer_register_schema liur")

    patch_lines = [line for line in text.splitlines() if line.startswith("patch:")]
    assert patch_lines == ["patch:"], text
    patch = yaml.safe_load(text)["patch"]
    assert patch["schema_list/@next 3"] == {"schema": "liur"}
    assert patch["schema_list/@next"] == {"schema": "phah_taibun"}


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_register_schema_creates_a_single_patch_anchor_for_comment_only_files(tmp_path, script):
    text, _ = _run_installer_function(tmp_path, script, "# nothing yet\n", "installer_register_schema liur")
    assert [line for line in text.splitlines() if line.startswith("patch:")] == ["patch:"]
    assert yaml.safe_load(text)["patch"]["schema_list/@next"] == {"schema": "liur"}


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_normalizer_remembers_all_three_toggles_and_keeps_the_users_own_options(tmp_path, script):
    """R-03 / decision 3: poj_mode, full_romanization, hanlo_manual are remembered; the
    reset-every-session emoji switch is not, even when an older install saved it."""
    legacy = (
        "patch:\n"
        "  schema_list/@next:\n    schema: phah_taibun\n"
        "  switcher/save_options/@before 0: poj_mode\n"
        "  switcher/save_options/@next: full_romanization\n"
        "  switcher/save_options/@next 1: hanlo_manual\n"
        "  switcher/save_options/@next 2: emoji_conversion\n"
        "  menu/page_size: 7\n"
    )
    text, _ = _run_installer_function(tmp_path, script, legacy, "installer_normalize_default_custom")
    patch = yaml.safe_load(text)["patch"]

    saved = {value for key, value in patch.items() if key.startswith("switcher/save_options/@")}
    assert saved == {"poj_mode", "full_romanization", "hanlo_manual"}
    assert patch["menu/page_size"] == 7
    assert text.count("poj_mode") == 1, "rerunning must stay idempotent"


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_normalizer_keeps_a_users_block_style_save_options_list(tmp_path, script):
    """R-03: the old normalizer deleted the header of the user's own list and orphaned its items."""
    mine = (
        "patch:\n"
        "  schema_list/@next:\n    schema: phah_taibun\n"
        "  switcher/save_options:\n    - full_shape\n    - my_option\n"
    )
    text, _ = _run_installer_function(tmp_path, script, mine, "installer_normalize_default_custom")
    patch = yaml.safe_load(text)["patch"]

    assert patch["switcher/save_options"] == ["full_shape", "my_option"]
    assert patch["schema_list/@next"] == {"schema": "phah_taibun"}
    assert not [key for key in patch if key.startswith("switcher/save_options/@")]


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_save_options_upgrade_adds_only_the_missing_toggle(tmp_path, script):
    """A 0.2x install saved two toggles; upgrading must add hanlo_manual without duplicating the rest."""
    old = (
        "patch:\n"
        "  switcher/save_options/@before 0: poj_mode\n"
        "  switcher/save_options/@next: full_romanization\n"
        "  schema_list/@next:\n    schema: phah_taibun\n"
    )
    text, _ = _run_installer_function(tmp_path, script, old, "installer_ensure_save_options")
    patch = yaml.safe_load(text)["patch"]

    saved = sorted(value for key, value in patch.items() if key.startswith("switcher/save_options/@"))
    assert saved == ["full_romanization", "hanlo_manual", "poj_mode"]
    assert [line for line in text.splitlines() if line.startswith("patch:")] == ["patch:"]


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_bopomofo_prompt_only_appears_when_an_explicit_schema_list_replaced_the_builtins(tmp_path, script):
    """R-21: with @next the built-in list already has bopomofo; adding it again duplicated the entry."""
    text, out = _run_installer_function(tmp_path, script, NEXT_FORM_YAML, "installer_bopomofo_prompt", answer="\n")
    assert text == NEXT_FORM_YAML and "注音" not in out

    explicit = "patch:\n  schema_list:\n    - schema: luna_pinyin\n    - schema: phah_taibun\n"
    text, out = _run_installer_function(tmp_path, script, explicit, "installer_bopomofo_prompt", answer="\n")
    assert "注音" in out
    assert text.count("schema: bopomofo") == 1

    text, out = _run_installer_function(tmp_path, script, text, "installer_bopomofo_prompt", answer="\n")
    assert "注音" not in out and text.count("schema: bopomofo") == 1, "already registered: do not ask again"


@pytest.mark.parametrize("script", SHELL_INSTALLERS)
def test_liur_download_never_overwrites_the_users_installation_state(script):
    """R-05 (decision 4 keeps liur as the interactive default; only the overwrite is fixed)."""
    body = read(script)
    excluded = body[body.index("rime_liur_installer_linux.sh) continue ;;") :]
    assert "installation.yaml|user.yaml) continue ;;" in excluded.split("esac", 1)[0]
    assert '*) schemas="both" ;;' in body, "interactive default stays 寫台文 + 嘸蝦米"


def test_windows_installer_never_overwrites_installation_state_or_resets_unknown_save_options():
    installer = read("install_windows.ps1")
    assert '"^installation\\.yaml$"' in installer and '"^user\\.yaml$"' in installer
    assert "switcher/save_options/@next 1: hanlo_manual" in installer
    # only the installer's own @-form lines are rewritten, never a blanket match on save_options
    assert "if ($line -match 'switcher/save_options') { continue }" not in installer
    assert "Exit-Installer" in installer and "function Register-UserFont" in installer


def test_macos_installer_piped_into_bash_does_not_start_with_an_unbound_variable_error(tmp_path):
    """R-22: under `set -u`, `curl | bash` has no BASH_SOURCE and the first output looked like a failure.
    With no curl on PATH the script must reach its own 'needs curl' message instead."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "bash").symlink_to(shutil.which("bash"))
    proc = subprocess.run(
        [str(bin_dir / "bash"), "-s"],
        input=read("scripts/install_macos.sh"),
        capture_output=True,
        text=True,
        env={"PATH": str(bin_dir), "HOME": str(tmp_path)},
        cwd=tmp_path,
    )
    assert "unbound variable" not in proc.stderr, proc.stderr
    assert "需要 curl" in proc.stderr, proc.stderr


def _run_macos_one_liner(tmp_path, latest: str, serve_script: bool) -> tuple[subprocess.CompletedProcess, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "mktemp", "sed", "head", "cat", "dirname", "rm"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    log = tmp_path / "curl.log"
    (bin_dir / "shasum").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "curl").write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{log}"\n'
        'url=""; out=""\n'
        'while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; http*) url="$1"; shift;; *) shift;; esac; done\n'
        'case "$url" in\n'
        f'  */releases/latest) echo \'{{"tag_name": "v{latest}"}}\';;\n'
        + (
            f"  */v{latest}/scripts/install_macos.sh)\n"
            '    printf \'echo RELEASE-SCRIPT "$PHAH_TAIBUN_RELEASE_SCRIPT"\\n\' > "$out";;\n'
            if serve_script
            else ""
        )
        + "  *) exit 22;;\n"
        "esac\n"
    )
    (bin_dir / "shasum").chmod(0o755)
    (bin_dir / "curl").chmod(0o755)
    proc = subprocess.run(
        [str(bin_dir / "bash"), "-s"],
        input=read("scripts/install_macos.sh"),
        capture_output=True,
        text=True,
        env={"PATH": str(bin_dir), "HOME": str(tmp_path), "TMPDIR": str(tmp_path)},
        cwd=tmp_path,
    )
    return proc, log.read_text()


def _script_version() -> str:
    return re.search(r'^RELEASE_VERSION="([^"]+)"', read("scripts/install_macos.sh"), re.M).group(1)


@pytest.mark.parametrize("latest", ["9.9.9", "same"])
def test_macos_one_liner_always_runs_the_release_own_installer(tmp_path, latest):
    """`curl main/install_macos.sh | bash` installs the latest release's files, so the release's own
    installer must run them: main may change after the tag without a version bump ("same")."""
    proc, log = _run_macos_one_liner(tmp_path, _script_version() if latest == "same" else latest, True)
    assert proc.returncode == 0, proc.stderr
    assert "RELEASE-SCRIPT 1" in proc.stdout, proc.stdout + proc.stderr
    # the piped main script stopped there: it fetched no file list itself
    assert "git/trees" not in log


def test_macos_one_liner_child_installs_the_tag_the_parent_resolved(tmp_path):
    """A release published between the parent's and the child's lookup must not mix scripts and files:
    the child installs exactly the tag whose script it is."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("bash", "mktemp", "sed", "head", "cat", "dirname", "rm", "awk"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    child = tmp_path / "child.sh"
    child.write_text(read("scripts/install_macos.sh"))
    log, count = tmp_path / "curl.log", tmp_path / "latest.count"
    (bin_dir / "shasum").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "curl").write_text(
        "#!/bin/sh\n"
        f'echo "$@" >> "{log}"\n'
        'url=""; out=""\n'
        'while [ $# -gt 0 ]; do case "$1" in -o) out="$2"; shift 2;; http*) url="$1"; shift;; *) shift;; esac; done\n'
        'case "$url" in\n'
        "  */releases/latest)\n"
        f'    if [ -f "{count}" ]; then echo \'{{"tag_name": "v9.9.10"}}\'; '
        f'else : > "{count}"; echo \'{{"tag_name": "v9.9.9"}}\'; fi;;\n'
        f'  */v9.9.9/scripts/install_macos.sh) cat "{child}" > "$out";;\n'
        "  *) exit 22;;\n"
        "esac\n"
    )
    (bin_dir / "shasum").chmod(0o755)
    (bin_dir / "curl").chmod(0o755)
    subprocess.run(
        [str(bin_dir / "bash"), "-s"],
        input=read("scripts/install_macos.sh"),
        capture_output=True,
        text=True,
        env={"PATH": str(bin_dir), "HOME": str(tmp_path), "TMPDIR": str(tmp_path)},
        cwd=tmp_path,
    )
    trees = [line for line in log.read_text().splitlines() if "git/trees" in line]
    assert trees and all("/v9.9.9?" in line for line in trees), trees


def test_macos_one_liner_fails_closed_without_the_release_installer(tmp_path):
    proc, log = _run_macos_one_liner(tmp_path, "9.9.9", False)
    assert proc.returncode != 0
    assert "git/trees" not in log, "must not install release files with a mismatched script"


def _awk_filter_for_macos_tree(paths: list[str]) -> list[str]:
    """Run the real tree-JSON awk filter from install_macos.sh on a fake GitHub tree."""
    macos = read("scripts/install_macos.sh")
    start = macos.index('awk \'\n            /"truncated"')
    program = macos[start + len("awk '") : macos.index('\n        \' "$tree_json"', start)]
    tree = json.dumps(
        {"tree": [{"path": p, "mode": "100644", "type": "blob", "size": 10} for p in paths]}, indent=2
    )  # GitHub returns the tree pretty-printed; the filter is line based
    out = subprocess.run(["awk", program], input=tree, capture_output=True, text=True, check=True).stdout
    return [line.split("\t")[0] for line in out.splitlines()]


def test_macos_one_line_install_selects_the_emoji_opencc_files():
    kept = _awk_filter_for_macos_tree(
        [
            "opencc/phah_emoji.json",
            "opencc/emoji_taigi.txt",
            "schema/phah_taibun.dict.yaml",
            "docs/index.html",
            "rime.lua",
        ]
    )
    assert "opencc/phah_emoji.json" in kept and "opencc/emoji_taigi.txt" in kept
    assert "docs/index.html" not in kept


RIME_STUB_TOOLS = (
    "bash", "sh", "dirname", "basename", "sed", "head", "tail", "grep", "awk", "tr", "mktemp", "cp", "mv", "rm",
    "date", "cat", "ls", "mkdir", "ln", "wc", "cut", "sort", "uniq", "sleep", "uname", "tee", "cmp", "env", "git",
)  # fmt: skip


def _run_linux_installer_scripted(tmp_path: Path, existing: str | None, *, schemas: str, extra_env=None, tools=()):
    """Run the real install_linux.sh end to end in a scratch HOME with stubbed Rime front-ends."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in RIME_STUB_TOOLS:
        found = shutil.which(tool)
        if found and not (bin_dir / tool).exists():
            (bin_dir / tool).symlink_to(found)
    for name, body in {
        "fcitx5-remote": "exit 0",
        "ibus": "exit 0",
        "rime_deployer": "exit 0",
        "fc-list": "echo Iansui",
        **dict.fromkeys(tools, "exit 0"),
    }.items():
        stub = bin_dir / name
        stub.write_text(f"#!/bin/sh\n{body}\n")
        stub.chmod(0o755)
    home = tmp_path / "home"
    rime = home / "rime"
    rime.mkdir(parents=True)
    if existing is not None:
        (rime / "default.custom.yaml").write_text(existing, encoding="utf-8")
    env = {"PATH": str(bin_dir), "HOME": str(home), "TMPDIR": str(tmp_path), "RIME_DIR": str(rime)}
    env.update(extra_env or {})
    if schemas:
        env["PHAH_TAIBUN_SCHEMAS"] = schemas
    proc = subprocess.run(
        [str(bin_dir / "bash"), "scripts/install_linux.sh"],
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
        cwd=".",
    )
    return proc, rime


def test_linux_install_registers_phah_with_next_so_builtin_schemas_survive(tmp_path):
    """R-02: a file without any schema list used to get `schema_list/+:` + `- schema:`, which the
    normalizer turned into an explicit list that removed every built-in schema."""
    proc, rime = _run_linux_installer_scripted(tmp_path, "patch:\n  menu/page_size: 7\n", schemas="phah")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (rime / "default.custom.yaml").read_text(encoding="utf-8")
    patch = yaml.safe_load(text)["patch"]

    assert [line for line in text.splitlines() if line.startswith("patch:")] == ["patch:"]
    assert patch["menu/page_size"] == 7
    assert "schema_list" not in patch and "schema_list/+" not in patch
    registered = [value["schema"] for key, value in patch.items() if key.startswith("schema_list/@next")]
    assert registered == ["phah_taibun", "phah_taibun_telex", "phah_taibun_fluency"]
    saved = {value for key, value in patch.items() if key.startswith("switcher/save_options/@")}
    assert saved == {"poj_mode", "full_romanization", "hanlo_manual"}
    assert (rime / "phah_taibun.schema.yaml").is_file() and (rime / "opencc" / "phah_emoji.json").is_file()


def test_linux_install_into_a_fresh_rime_dir_uses_the_shipped_file_and_keeps_one_patch(tmp_path):
    proc, rime = _run_linux_installer_scripted(tmp_path, None, schemas="phah")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (rime / "default.custom.yaml").read_text(encoding="utf-8")
    assert [line for line in text.splitlines() if line.startswith("patch:")] == ["patch:"]
    assert "emoji_conversion" not in yaml.safe_load(text)["patch"].values()


def test_linux_liur_only_install_does_not_register_schemas_it_did_not_install(tmp_path):
    """R-11."""
    proc, rime = _run_linux_installer_scripted(tmp_path, "patch:\n  menu/page_size: 7\n", schemas="liur")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    text = (rime / "default.custom.yaml").read_text(encoding="utf-8")
    assert "phah_taibun" not in text and "save_options" not in text
    assert not (rime / "phah_taibun.schema.yaml").exists()


def test_linux_installer_honors_rime_dir_and_prefers_the_framework_whose_dir_exists(tmp_path):
    """R-20: RIME_DIR points anywhere (Flatpak fcitx5 etc.); with both frameworks installed and only
    an ibus Rime dir present, ibus must win."""
    proc, rime = _run_linux_installer_scripted(tmp_path / "override", None, schemas="phah")
    assert "Rime 框架：fcitx5" in proc.stdout and (rime / "phah_taibun.schema.yaml").is_file()  # noqa: RUF001

    both = tmp_path / "both"
    both.mkdir()
    proc, rime = _run_linux_installer_scripted(both, None, schemas="phah", extra_env={"RIME_DIR": ""})
    # RIME_DIR="" is "unset" for the installer: ibus dir does not exist either -> fcitx5 default
    assert "Rime 框架：fcitx5" in proc.stdout, proc.stdout + proc.stderr  # noqa: RUF001

    ibus_only = tmp_path / "ibus_only"
    ibus_only.mkdir()
    home = ibus_only / "home"
    (home / ".config" / "ibus" / "rime").mkdir(parents=True)
    proc, _ = _run_linux_installer_scripted(
        ibus_only, None, schemas="phah", extra_env={"RIME_DIR": "", "HOME": str(home)}
    )
    assert "Rime 框架：ibus" in proc.stdout, proc.stdout + proc.stderr  # noqa: RUF001
    assert (home / ".config" / "ibus" / "rime" / "phah_taibun.schema.yaml").is_file()


def test_linux_installer_warns_loudly_when_the_lua_plugin_is_missing(tmp_path):
    """R-10: without librime-lua the install 'succeeds' but every lua_* component is dead."""
    proc, _ = _run_linux_installer_scripted(
        tmp_path / "missing", None, schemas="phah", extra_env={"LUA_PLUGIN_GLOBS": str(tmp_path / "nope.so")}
    )
    assert "librime-lua" in proc.stdout and "[warn]" in proc.stdout

    plugin = tmp_path / "librime-lua.so"
    plugin.write_text("")
    (tmp_path / "present").mkdir()
    proc, _ = _run_linux_installer_scripted(
        tmp_path / "present", None, schemas="phah", extra_env={"LUA_PLUGIN_GLOBS": str(plugin)}
    )
    assert "librime-lua 外掛" in proc.stdout and "找不到 librime-lua" not in proc.stdout


def test_linux_liur_fonts_go_to_a_defined_font_dir_even_when_iansui_is_already_installed():
    """R-12: FONT_DIR used to be set only in the branch that downloads Iansui."""
    linux = read("scripts/install_linux.sh")
    assert linux.index('FONT_DIR="${FONT_DIR:-$HOME/.local/share/fonts}"') < linux.index("installer_install_liur() {")
    assert 'FONT_DIR="$HOME/.local/share/fonts/iansui"' not in linux
    assert 'fc-cache -f "$FONT_DIR"' in linux


def test_installers_pause_before_continuing_so_ctrl_c_is_possible():
    """R-21: 「按 Ctrl+C 終止」 used to scroll by with no chance to act."""
    for script in SHELL_INSTALLERS:
        assert "按 Enter 繼續安裝，或 Ctrl+C 終止" in read(script), script  # noqa: RUF001


def test_windows_setup_is_fixed_to_its_per_user_dir_and_uninstalls_what_it_installed():
    """R-14: the installer hard-codes %LOCALAPPDATA%\\Phah Tai-bun, so the wizard must not offer another folder."""
    iss = read("packaging/windows/phah-taibun.iss")
    assert "DisableDirPage=yes" in iss
    assert "SetupIconFile=icons\\icon.ico" in iss
    uninstall = iss.split("[UninstallDelete]", 1)[1].split("[Code]", 1)[0]
    for name in ("phah_taibun*.schema.yaml", "phah_taibun.dict.yaml", "lua\\phah_taibun_*.lua", "phah_emoji.json"):
        assert name in uninstall, name
    assert "custom.dict" not in uninstall and "phrase.dict" not in uninstall, "the user's own dictionaries stay"
    assert "CurUninstallStepChanged" in iss


def test_release_packages_wait_for_complete_verification_gate():
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    jobs = workflow["jobs"]
    source_archive = "\n".join(step.get("run", "") for step in jobs["package-source"]["steps"])
    verify_commands = "\n".join(step.get("run", "") for step in jobs["verify"]["steps"])

    assert "uv run pytest" in verify_commands
    # Real-engine corpus replays are verified locally pre-tag (owner decision
    # 2026-09-25): the CI gate must keep them excluded, not silently re-add
    # an hour-long stall. Since the real_rime marker (2026-09-29) the
    # exclusion lives in pyproject addopts + the marker on the module — pin
    # all three pieces so removing any one trips this test. e2e (browser
    # extension, 2026-10-12) rides the same default exclusion.
    assert "--ignore=tests/test_real_rime.py" not in verify_commands
    assert "addopts = \"-m 'not real_rime and not e2e'\"" in read("pyproject.toml")
    assert "pytestmark = pytest.mark.real_rime" in read("tests/test_real_rime.py")
    assert "uv run ruff check" in verify_commands
    assert "luac5.4 -p" in verify_commands
    assert "bash -n" in verify_commands
    # The default suite drives the real Lua modules (test_lua_romanization
    # etc.); the trimmed verify job installs only lua5.4, no librime/g++.
    assert "lua5.4" in verify_commands
    for package_job in ("package-source", "package-windows"):
        assert jobs[package_job]["needs"] == "verify"
    assert "opencc" in source_archive, "the source release must bundle runtime Emoji OpenCC data"


def test_packaging_docs_warn_about_rime_engine_dependency():
    windows_doc = read("packaging/windows/README.md")
    mac_doc = read("packaging/macos/README.md")
    user_doc = read("docs/packaged-installers.md")

    assert "Weasel" in windows_doc
    assert "Squirrel" in mac_doc
    assert "不會覆蓋" in windows_doc
    assert "不會覆蓋" in mac_doc
    assert "PhahTaiBunSetup.exe" in user_doc


def test_release_workflow_attaches_packaged_installers():
    workflow = read(".github/workflows/release.yml")

    assert "package-windows" in workflow and "uses: ./.github/workflows/windows.yml" in workflow
    assert "packaging/macos/build-pkg.sh" not in workflow
    assert "PhahTaiBun.pkg" not in workflow
    assert "PhahTaiBunSetup.exe" in workflow and "PhahTaiBunSetup-Transformer.exe" in workflow
    windows = read(".github/workflows/windows.yml")
    assert "Inno Setup 6\\ISCC.exe" in windows and "/DTRANSFORMER" in windows


def test_macos_public_install_is_cli_not_pkg():
    """macOS follows rime-liur/Linux: curl or copy, no unverifiable .pkg."""
    homepage = read("docs/index.html")
    readme = read("README.md")
    guide = read("docs/user-guide.md")
    quickstart = read("docs/quickstart-card.md")
    macos_panel = homepage.split('id="panel-macos"', 1)[1].split('id="panel-linux"', 1)[0]

    assert "install_macos.sh" in macos_panel
    assert "curl -fsSL" in macos_panel
    assert "PhahTaiBun.pkg" not in macos_panel
    assert "scripts/install_macos.sh" in readme
    assert "scripts/install_macos.sh" in guide
    assert "scripts/install_macos.sh" in quickstart
    assert "PhahTaiBun.pkg" not in readme
    assert "PhahTaiBun.pkg" not in guide
    assert "PhahTaiBun.pkg" not in quickstart
    faq = homepage.split("這是手機輸入法嗎", 1)[1].split("</details>", 1)[0]
    assert "官方安裝包是電腦版" not in faq
    assert "指令" in faq


def test_public_docs_explain_supported_update_paths_and_preservation():
    readme = read("README.md")
    guide = read("docs/user-guide.md")
    quickstart = read("docs/quickstart-card.md")
    packaged = read("docs/packaged-installers.md")
    homepage = read("docs/index.html")

    for document in (readme, guide, quickstart, packaged, homepage):
        assert "更新寫台文" in document
    assert "git pull --ff-only" in readme
    assert "git pull --ff-only" in guide
    assert "PhahTaiBunSetup.exe" in packaged
    assert "scripts/install_macos.sh" in packaged
    assert "自訂詞庫" in guide
    assert "重新部署" in guide


def test_android_community_install_is_documented_without_apk():
    """Android uses existing Rime frontends; no schema change, no official APK."""
    android = read("docs/android.md")
    homepage = read("docs/index.html")
    sidebar = read("docs/_sidebar.md")
    guide = read("docs/user-guide.md")
    readme = read("README.md")

    assert "Trime" in android
    assert "fcitx5-android" in android
    assert "librime-lua" in android
    assert "phah_taibun.schema.yaml" in android
    assert "沒有官方 APK" in android or "沒有 APK" in android
    assert "android.md" in sidebar
    assert 'data-tab="android"' in homepage
    assert 'href="manual/android/"' in homepage
    assert "android.md" in guide
    assert "docs/android.md" in readme
    assert "panel-android" in homepage

    workflow = read(".github/workflows/release.yml")
    assert "docs/android.md" in workflow


def test_windows_installer_offers_boshiamy_as_optional_schema_choice():
    """irm|iex must let the user pick 寫台文 / 嘸蝦米 / both, from the public rime-liur-arch fork."""
    installer = read("install_windows.ps1")

    assert "soanseng/rime-liur-arch" in installer
    assert "嘸蝦米" in installer
    assert "$env:PHAH_TAIBUN_SCHEMAS" in installer
    assert "-Schemas" in installer
    assert "configs\\liur.schema.yaml" in installer
    assert "liur.chinese-only.schema.yaml" in installer
    assert "easy_en" in installer


def test_windows_installer_merges_liur_rime_lua_and_preserves_custom_files():
    """liur rime.lua defines full functions; append whole file by marker, never clobber phah requires."""
    installer = read("install_windows.ps1")

    assert "liu_w2c_sorter" in installer
    assert "openxiami_CustomWord.dict.yaml" in installer
    # rime.lua must not be in the bulk root-file download list, or it overwrites
    # the phah registrations before the merge can detect them.
    assert '$path -notmatch "/" -and $path -ne "rime.lua"' in installer


def test_windows_installer_backs_up_and_asks_which_existing_schemas_to_keep():
    """Installer must back up default.custom.yaml (timestamped) and ask what to keep."""
    installer = read("install_windows.ps1")

    assert "default.custom.yaml.backup-" in installer
    assert "要保留" in installer


def test_windows_installer_keeps_bopomofo_by_default():
    """注音 must survive the install; offer to add bopomofo when missing."""
    installer = read("install_windows.ps1")

    assert "bopomofo" in installer
    assert "注音" in installer


def test_windows_installer_never_prunes_the_schemas_it_installs():
    """A 'keep only these' answer must not unregister what this run is installing."""
    installer = read("install_windows.ps1")

    assert "$protectedIds" in installer
    assert '$protectedIds += @("phah_taibun", "phah_taibun_telex", "phah_taibun_fluency")' in installer
    assert '$protectedIds += "liur"' in installer


def test_windows_installer_never_slices_a_powershell_descending_range():
    """$lines[($lastIdx+1)..($count-1)] yields 4,3 when the schema list ends the file, duplicating the tail."""
    installer = read("install_windows.ps1")

    assert "function Get-RimeTail" in installer
    assert "[($lastIdx+1)..($lines.Count-1)]" not in installer
    assert installer.count("(Get-RimeTail -Lines $lines -AfterIndex $lastIdx)") >= 3


def test_windows_installer_normalizes_default_custom_with_comments():
    """After install, default.custom.yaml must be clean, commented, and normalized before deploy."""
    installer = read("install_windows.ps1")

    assert "function Convert-RimeDefaultCustom" in installer
    assert "Convert-RimeDefaultCustom -Path $defaultCustom" in installer
    assert "寫台文安裝工具維護" in installer
    # @next 形式必須保持 @next（不能改成明確列表，否則會蓋掉小狼毫內建注音/倉頡）  # noqa: RUF003
    assert "以 @next 附加在小狼毫內建清單之後" in installer
    assert "  schema_list/@next {0}:" in installer
    # normalizer 必須跳過自己輸出的區塊註解，否則重跑會在尾段累積（破壞冪等）  # noqa: RUF003
    assert "$managedComments" in installer
    call = installer.index("Convert-RimeDefaultCustom -Path $defaultCustom")
    deploy = installer.index("# Step 4: 部署 RIME")
    assert call < deploy


def test_windows_installer_reports_unexpected_errors_with_line_numbers():
    installer = read("install_windows.ps1")

    assert "\ntrap {" in installer
    assert "發生位置" in installer
    assert "PSVersionTable.PSVersion" in installer


def test_readme_documents_boshiamy_install_option():
    readme = read("README.md")

    assert "嘸蝦米" in readme


def _run_plugin_check(
    tmp_path,
    plugin: str,
    *,
    interactive: bool,
    answer: str = "",
    has_plugin: bool = False,
    manager: str = "apt-get",
    failing: tuple[str, ...] = (),
    header_body: str = "// librime header\n",
):
    """Run installer_ensure_<plugin> from install_linux.sh with stubbed tools; every stub logs its arguments.

    PATH holds only stubs and the few real tools the build function needs, so the host's
    package manager, compiler and network never answer.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    stubs = {
        manager: "",
        "sudo": "",
        "dpkg-architecture": "echo x86_64-linux-gnu",
        "nm": 'echo "0000 T PluginManager"',
        "git": 'for last; do :; done; mkdir -p "$last"',
        "curl": f'while [ $# -gt 0 ]; do [ "$1" = -o ] && printf "%s" "{header_body}" > "$2"; shift; done',
        "g++": "",
    }
    for name, extra in stubs.items():
        stub = bin_dir / name
        fail = "exit 1\n" if name in failing else ""
        stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n{fail}{extra}\nexit 0\n')
        stub.chmod(0o755)
    for tool in ("bash", "mktemp", "rm", "mkdir", "grep", "dirname"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    plugin_path = tmp_path / f"librime-{plugin}.so"
    if has_plugin:
        plugin_path.write_text("")
    script = Path("scripts/install_linux.sh").read_text(encoding="utf-8")
    block = script[script.index("# >>> plugin-installers") : script.index("# <<< plugin-installers")]
    harness = (
        "set -e\n"  # 佮出貨ê安裝腳本仝款
        'YELLOW=""; GREEN=""; NC=""\n'
        f"OCTAGRAM_PLUGIN_GLOBS={tmp_path / 'librime-octagram.so'}\n"
        f"PREDICT_PLUGIN_GLOBS={tmp_path / 'librime-predict.so'}\n"
        f"INSTALLER_IS_INTERACTIVE={'true' if interactive else 'false'}\n"
        f"{block}\ninstaller_ensure_{plugin}\necho JUST=${plugin.upper()}_JUST_INSTALLED\n"
    )
    env = {**os.environ, "PATH": str(bin_dir)}
    out = subprocess.run(
        [str(bin_dir / "bash"), "-c", harness],
        input=answer,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    calls = log.read_text().splitlines() if log.exists() else []
    return out.stdout, calls


def test_linux_installer_offers_sudo_install_of_missing_octagram_plugin(tmp_path):
    """揣無 octagram: 互動模式問一聲, Enter 就用 sudo 裝 (使用者干焦輸入密碼)。"""
    out, calls = _run_plugin_check(tmp_path, "octagram", interactive=True, answer="\n")
    assert calls == ["sudo apt-get install -y librime-plugin-octagram"], calls
    assert "JUST=true" in out


def test_linux_installer_uses_each_distro_package_for_octagram(tmp_path):
    """Fedora 套件名無仝; Arch 的 librime 內建; 會曉編的 (openSUSE) 家己編; 其他毋好亂執行 sudo。"""
    expected = {
        "dnf": ["sudo dnf install -y librime-octagram"],
        "pacman": ["sudo pacman -S --needed librime"],
        "xbps-install": [],
    }
    for manager, calls_expected in expected.items():
        (tmp_path / manager).mkdir()
        out, calls = _run_plugin_check(
            tmp_path / manager,
            "octagram",
            interactive=True,
            answer="\n",
            manager=manager,
        )
        assert calls == calls_expected, (manager, calls, out)
    assert "Void" in out and "lotem/librime-octagram" in out


def test_linux_installer_builds_octagram_on_opensuse(tmp_path):
    """openSUSE 無 octagram 套件 (2026-12): 裝 devel 套件、對系統 librime 編, 裝入 /usr/lib64/rime-plugins。"""
    out, calls = _run_plugin_check(tmp_path, "octagram", interactive=True, answer="\n", manager="zypper")
    assert calls[0].startswith("sudo zypper --non-interactive install gcc-c++ git curl librime-devel"), calls
    assert "librime-private-devel" in calls[0]  # rime/gear/grammar.h 等私有標頭
    assert any(c.startswith("git clone") and "lotem/librime-octagram" in c for c in calls), calls
    assert calls[-1].startswith("sudo install -D -m 0644 ") and calls[-1].endswith(
        "/librime-octagram/librime-octagram.so /usr/lib64/rime-plugins/librime-octagram.so"
    ), calls
    assert "JUST=true" in out


def test_linux_installer_never_runs_sudo_without_a_terminal_or_consent(tmp_path):
    """管線/CI 干焦印指令; 回答 n 就略過; 外掛已經有就恬恬。"""
    cases = {
        "pipe": {"interactive": False},
        "no": {"interactive": True, "answer": "n\n"},
    }
    cases["has"] = {"interactive": True, "has_plugin": True}
    results = {}
    for name, kwargs in cases.items():
        (tmp_path / name).mkdir()
        results[name] = _run_plugin_check(tmp_path / name, "octagram", **kwargs)
    out, calls = results["pipe"]
    assert calls == [] and "sudo apt-get install -y librime-plugin-octagram" in out
    out, calls = results["no"]
    assert calls == [] and "JUST=false" in out
    out, calls = results["has"]
    assert calls == [] and "揣無" not in out


def test_linux_installer_builds_predict_plugin_with_librimes_own_darts_on_debian(
    tmp_path,
):
    """Debian/Ubuntu 無打包 librime-predict: 裝編譯工具、對系統 librime-dev 編。
    darts.h 愛用 librime 的 (darts-clone), 排佇 /usr/include 頭前: Debian 的 darts 套件
    是原版 Darts (8 bytes/unit), 編出來的外掛讀袂著 predict.db (載入成功, 查詢攏落空)。"""
    out, calls = _run_plugin_check(tmp_path, "predict", interactive=True, answer="\n")
    apt_call = next(c for c in calls if c.startswith("sudo apt-get"))
    assert apt_call.startswith("sudo apt-get install -y build-essential git curl librime-dev"), calls
    assert " darts " not in f"{apt_call} "  # the apt `darts` package is the wrong (8-byte) implementation
    assert any(c.startswith("git clone") and "rime/librime-predict" in c for c in calls), calls
    darts_call = next(c for c in calls if c.startswith("curl") and c.endswith("/include/darts.h"))
    assert "rime/librime/" in darts_call, darts_call
    compile_call = next(c for c in calls if c.startswith("g++"))
    include_dir = re.search(r"-I (\S+/include) ", compile_call).group(1)
    assert darts_call.split(" -o ")[1].startswith(include_dir), (
        darts_call,
        compile_call,
    )
    assert compile_call.index(f"-I {include_dir} ") < compile_call.index("-I /usr/include"), compile_call
    assert "-lrime" in compile_call and "librime-predict.so" in compile_call
    assert calls[-1].startswith("sudo install -D -m 0644 ") and calls[-1].endswith(
        "/librime-predict/librime-predict.so /usr/lib/x86_64-linux-gnu/rime-plugins/librime-predict.so"
    ), calls
    assert "JUST=true" in out


def test_linux_installer_never_installs_a_plugin_whose_build_step_failed(tmp_path):
    """build 函式是佇 `&& ok=true` 內底呼叫--ê, set -e 無效: 任何一步失敗攏袂使繼續去 sudo install。
    特別是 darts.h 下載失敗: 若猶原編, 會用著 Debian 的 darts 套件, 編出讀袂著 predict.db 的外掛。"""
    for tool in ("git", "curl", "g++"):
        (tmp_path / tool).mkdir()
        out, calls = _run_plugin_check(tmp_path / tool, "predict", interactive=True, answer="\n", failing=(tool,))
        assert not any(c.startswith("sudo install") for c in calls), (tool, calls)
        assert "JUST=false" in out and "安裝無成功" in out, (tool, out)
        if tool == "curl":
            assert not any(c.startswith("g++") for c in calls), calls
        if tool == "git":
            assert not any(c.startswith(("curl", "g++")) for c in calls), calls
    # 標頭下載「成功」但是空檔嘛袂使編
    (tmp_path / "empty").mkdir()
    out, calls = _run_plugin_check(tmp_path / "empty", "predict", interactive=True, answer="\n", header_body="")
    assert not any(c.startswith(("g++", "sudo install")) for c in calls), calls
    assert "JUST=false" in out


def test_linux_installer_uses_each_distro_package_for_predict(tmp_path):
    """Fedora、Alpine 有獨立套件; Arch 的 librime 內建; openSUSE 家己編; 其他毋好亂執行 sudo。"""
    expected = {
        "dnf": ["sudo dnf install -y librime-predict"],
        "apk": ["sudo apk add librime-plugin-predict"],
        "pacman": ["sudo pacman -S --needed librime"],
        "xbps-install": [],
    }
    for manager, calls_expected in expected.items():
        (tmp_path / manager).mkdir()
        out, calls = _run_plugin_check(
            tmp_path / manager,
            "predict",
            interactive=True,
            answer="\n",
            manager=manager,
        )
        assert calls == calls_expected, (manager, calls, out)
    assert "rime/librime-predict" in out
    (tmp_path / "zypper").mkdir()
    out, calls = _run_plugin_check(tmp_path / "zypper", "predict", interactive=True, answer="\n", manager="zypper")
    assert calls[-1].endswith("/usr/lib64/rime-plugins/librime-predict.so"), calls
    assert "JUST=true" in out


def test_linux_installer_never_builds_predict_without_a_terminal_or_consent(tmp_path):
    cases = {
        "pipe": {"interactive": False},
        "no": {"interactive": True, "answer": "n\n"},
    }
    cases["has"] = {"interactive": True, "has_plugin": True}
    results = {}
    for name, kwargs in cases.items():
        (tmp_path / name).mkdir()
        results[name] = _run_plugin_check(tmp_path / name, "predict", **kwargs)
    out, calls = results["pipe"]
    assert calls == [] and "sudo apt-get install -y" in out
    out, calls = results["no"]
    assert calls == [] and "JUST=false" in out
    out, calls = results["has"]
    assert calls == [] and "揣無" not in out


def _run_squirrel_check(tmp_path, *, version: str, interactive: bool, answer: str = "", brew_has_cask: bool = True):
    """Run installer_check_squirrel_version from install_macos.sh with PlistBuddy and brew stubbed."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "calls.log"
    plist = bin_dir / "PlistBuddy"
    plist.write_text(f"#!/bin/sh\necho {version}\n")
    plist.chmod(0o755)
    list_status = 0 if brew_has_cask else 1
    brew = bin_dir / "brew"
    brew.write_text(f'#!/bin/sh\n[ "$1" = list ] && exit {list_status}\necho "brew $*" >> "{log}"\nexit 0\n')
    brew.chmod(0o755)
    for tool in ("bash", "awk"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    script = Path("scripts/install_macos.sh").read_text(encoding="utf-8")
    start = script.index('SQUIRREL_MIN_VERSION="')
    block = script[start : script.index("\ninstaller_check_squirrel_version\n", start)]
    harness = (
        "set -e\n"
        'YELLOW=""; GREEN=""; NC=""\n'
        f'SQUIRREL_APP="{tmp_path}"; PLISTBUDDY="{plist}"\n'
        f"INSTALLER_IS_INTERACTIVE={'true' if interactive else 'false'}\n"
        f"{block}\ninstaller_check_squirrel_version\n"
    )
    env = {**os.environ, "PATH": str(bin_dir)}
    out = subprocess.run(
        [str(bin_dir / "bash"), "-c", harness], input=answer, capture_output=True, text=True, env=env, check=True
    )
    calls = log.read_text().splitlines() if log.exists() else []
    return out.stdout, calls


def test_macos_installer_offers_squirrel_upgrade_when_it_lacks_the_plugins(tmp_path):
    """鼠鬚管 0.18 以前的 librime 無 predict (librime 1.10 起才編入): 問欲用 Homebrew 升級無。
    Homebrew 的 cask 號做 squirrel-app (squirrel 這个名已經無去)。"""
    cases = {
        "old": {"version": "0.16.2", "interactive": True, "answer": "\n"},
        "old_not_brewed": {"version": "0.16.2", "interactive": True, "answer": "\n", "brew_has_cask": False},
        "old_pipe": {"version": "0.16.2", "interactive": False},
        "old_no": {"version": "0.16.2", "interactive": True, "answer": "n\n"},
        "new": {"version": "1.1.2", "interactive": True, "answer": "\n"},
        "edge": {"version": "0.18", "interactive": True, "answer": "\n"},
    }
    results = {}
    for name, kwargs in cases.items():
        (tmp_path / name).mkdir()
        results[name] = _run_squirrel_check(tmp_path / name, **kwargs)
    assert results["old"][1] == ["brew upgrade --cask squirrel-app"]
    assert results["old_not_brewed"][1] == ["brew install --cask squirrel-app"]
    out, calls = results["old_pipe"]
    assert calls == [] and "brew upgrade --cask squirrel-app" in out
    assert results["old_no"][1] == []
    for name in ("new", "edge"):
        out, calls = results[name]
        assert calls == [] and "傷舊" not in out, (name, out)


def test_release_workflow_installs_what_the_emoji_engine_gate_needs():
    """build_taigi_emoji.py --check uses the real engine harness: it needs rime_api.h (librime-dev),
    g++, the lua plugin and the octagram plugin, not just the runtime."""
    workflow = yaml.safe_load(read(".github/workflows/release.yml"))
    steps = workflow["jobs"]["package-android"]["steps"]
    commands = "\n".join(step.get("run", "") for step in steps)
    for package in ("librime-dev", "librime-bin", "librime-plugin-lua", "librime-plugin-octagram", "g++"):
        assert package in commands, package
    assert "scripts/build_taigi_emoji.py --check" in commands


def test_emoji_gate_workflow_runs_on_push_and_pr_with_the_engine():
    """Editing the Taigi emoji table must be caught on push/PR, not only at release time."""
    workflow = yaml.safe_load(read(".github/workflows/emoji-check.yml"))
    triggers = workflow[True]  # PyYAML reads the key `on` as True
    for event in ("push", "pull_request"):
        paths = triggers[event]["paths"]
        assert "scripts/taigi_emoji.tsv" in paths and "opencc/**" in paths, event
    steps = workflow["jobs"]["emoji-gate"]["steps"]
    commands = "\n".join(step.get("run", "") for step in steps)
    for package in ("librime-dev", "librime-bin", "librime-plugin-lua", "librime-plugin-octagram", "g++"):
        assert package in commands, package
    assert "scripts/build_taigi_emoji.py --check" in commands


def _run_rank_check(
    tmp_path,
    *,
    version: str,
    answer_env: str = "",
    stdin: str = "",
    built_for: str | None = None,
    failing: tuple[str, ...] = (),
    interactive: bool = True,
):
    """installer_ensure_rank with stubbed tools; version is the soname of the fake librime.so.1."""
    lib = tmp_path / "lib"
    (lib / "rime-plugins").mkdir(parents=True, exist_ok=True)
    real = lib / f"librime.so.{version}"
    real.write_text("")
    link = lib / "librime.so.1"
    if link.is_symlink():
        link.unlink()
    link.symlink_to(real)
    if built_for:
        (lib / "rime-plugins" / "librime-phah-rank.so").write_text(f"phah_rank for librime {built_for}")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    log = tmp_path / "calls.log"
    log.unlink(missing_ok=True)  # 仝一个 tmp_path 走第二擺: 干焦記這擺
    # 逐個 stub 攏愛有真的效果: curl 吐 tar 串流 (內底有 src/rime/common.h)、g++ 共 -o 个檔做出來佮記版本、
    # sudo install 共伊複製到位; 按呢「編了後 grep 會著版本」才是佇試驗腳本, 毋是試驗 stub。
    fake_src = tmp_path / "fake-src"
    (fake_src / "src/rime").mkdir(parents=True, exist_ok=True)
    (fake_src / "src/rime/common.h").write_text("")
    stubs = {
        "sudo": 'shift; [ "$1" = install ] && { shift 5; cp "$1" "$2"; }',
        "curl": f'exec tar czf - -C "{fake_src}" .',
        "g++": (
            'while [ $# -gt 1 ]; do case "$1" in -o) out="$2";; '
            '-DPHAH_RANK_LIBRIME=*) ver="${1#*=}";; esac; shift; done; '
            'echo "phah_rank for librime $ver" > "$out"'
        ),
    }
    for name in ("sudo", "curl", "g++"):
        stub = bin_dir / name
        fail = "exit 1\n" if name in failing else ""
        stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "{log}"\n{fail}{stubs[name]}\nexit 0\n')
        stub.chmod(0o755)
    for tool in (
        "bash",
        "readlink",
        "sort",
        "head",
        "sed",
        "printf",
        "cp",
        "grep",
        "tar",
        "gzip",
        "mktemp",
        "rm",
        "mkdir",
        "dirname",
        "basename",
        "echo",
    ):
        if not (bin_dir / tool).exists():
            (bin_dir / tool).symlink_to(shutil.which(tool))
    project = tmp_path / "project"
    (project / "packaging" / "android").mkdir(parents=True, exist_ok=True)
    (project / "packaging" / "android" / "phah_taibun.rank").write_text("model")
    (project / "packaging" / "librime-phah-rank" / "src").mkdir(parents=True, exist_ok=True)
    rime_dir = tmp_path / "rime"
    rime_dir.mkdir(exist_ok=True)
    for name in ("phah_taibun", "phah_taibun_telex"):
        shutil.copy(f"schema/{name}.schema.yaml", rime_dir / f"{name}.schema.yaml")
    script = Path("scripts/install_linux.sh").read_text(encoding="utf-8")
    start = script.index("RANK_LIBRIME_GLOBS=")  # 重排段落 (頭前hit行註解有全形括號)
    block = script[start : script.index("# <<< plugin-installers")]
    harness = (
        "set -e\n"
        'YELLOW=""; GREEN=""; NC=""\n'
        f'PROJ_DIR="{project}"\nRIME_DIR="{rime_dir}"\nRANK_LIBRIME_GLOBS="{lib}/librime.so.1"\n'
        f"INSTALLER_IS_INTERACTIVE={'true' if interactive else 'false'}\n"
        "installer_plugin_build_supported() { return 1; }\n"  # 這馬是 rank 自己裝編譯工具
        f"{block}\ninstaller_ensure_rank\necho RANK=$RANK_JUST_INSTALLED\n"
    )
    run = subprocess.run(
        [str(bin_dir / "bash"), "-c", harness],
        input=stdin,
        capture_output=True,
        text=True,
        env={**os.environ, "PATH": str(bin_dir), "PHAH_TRANSFORMER": answer_env},
    )
    assert run.returncode == 0, run.stderr
    out = run.stdout
    calls = log.read_text().splitlines() if log.exists() else []
    return out, calls, rime_dir


def _ranked(rime_dir: Path) -> list[str]:
    return [
        p.name for p in sorted(rime_dir.glob("*.schema.yaml")) if "phah_rank_filter" in p.read_text(encoding="utf-8")
    ]


def test_linux_installer_rank_needs_librime_117(tmp_path):
    """librime 1.16 以下無 max_sentences: 掛了重排設定嘛干焦出一句, 所以裝基本款, 免問、免編。"""
    for version in ("1.13.1", "1.16.0"):
        out, calls, rime_dir = _run_rank_check(tmp_path / version, version=version)
        assert not calls and _ranked(rime_dir) == [], (version, calls)
        assert not (rime_dir / "phah_taibun.rank").exists()
        assert "基本版" in out and "RANK=false" in out, out


def test_linux_installer_rank_builds_only_with_consent_and_patches_both_schemas(tmp_path):
    """預設愛問; 講 n 就基本款; 講要才編外掛、裝模型、kā 两个方案攏掛重排。"""
    out, calls, rime_dir = _run_rank_check(tmp_path / "no", version="1.18.0", stdin="n\n")
    assert not calls and _ranked(rime_dir) == [] and "RANK=false" in out, (calls, out)
    out, calls, rime_dir = _run_rank_check(tmp_path / "noninteractive", version="1.18.0", interactive=False)
    assert not calls and _ranked(rime_dir) == [], calls  # 無終端機: 袂使家己 sudo
    out, calls, rime_dir = _run_rank_check(tmp_path / "yes", version="1.18.0", stdin="\n")
    compile_call = next(c for c in calls if c.startswith("g++"))
    assert "-DPHAH_RANK_LIBRIME=1.18.0" in compile_call and "librime-1.18.0/src" in compile_call, compile_call
    assert calls[-1].startswith("sudo install -D -m 0644") and calls[-1].endswith("/rime-plugins/librime-phah-rank.so")
    assert _ranked(rime_dir) == ["phah_taibun.schema.yaml", "phah_taibun_telex.schema.yaml"]
    assert (rime_dir / "phah_taibun.rank").read_text() == "model" and "RANK=true" in out, out
    # PHAH_TRANSFORMER=yes 免問 (CI、腳本)
    out, calls, _ = _run_rank_check(tmp_path / "env", version="1.18.0", answer_env="yes")
    assert any(c.startswith("g++") for c in calls), calls


def test_linux_installer_rank_build_failure_keeps_the_basic_edition(tmp_path):
    out, calls, rime_dir = _run_rank_check(tmp_path, version="1.19.0", answer_env="yes", failing=("g++",))
    assert not any(c.startswith("sudo install") for c in calls), calls
    assert _ranked(rime_dir) == [] and not (rime_dir / "phah_taibun.rank").exists()
    assert "裝無成功" in out and "RANK=false" in out, out


def test_linux_installer_rank_rebuilds_after_a_librime_upgrade(tmp_path):
    """外掛是對舊版 librime 編--ê: 系統升級了後 ABI 可能無仝, 愛重編, 袂使干干仔啟用。"""
    out, calls, _ = _run_rank_check(tmp_path, version="1.19.0", built_for="1.18.0", answer_env="yes")
    assert any(c.startswith("g++") and "1.19.0" in c for c in calls), calls
    assert "RANK=true" in out, out
    # 已經是對這个版本編--ê: 直接入, 免閣編
    out, calls, _ = _run_rank_check(tmp_path, version="1.19.0", built_for="1.19.0", answer_env="yes")
    assert not any(c.startswith(("g++", "sudo")) for c in calls) and "RANK=false" in out, calls


def test_rank_schema_edits_are_identical_on_linux_apk_and_windows(tmp_path):
    """三台攏用仝一份重排設定: Linux 安裝腳本 ê sed 佇 build_trime_package.py 寫出--ê 逐位元組仝款."""
    from scripts import build_trime_package as B

    want = tmp_path / "want"
    B.write_rank_schema(want)
    got = tmp_path / "got"
    got.mkdir()
    for name in B.RANK_SCHEMAS:
        shutil.copy(f"schema/{name}", got / name)
    script = Path("scripts/install_linux.sh").read_text(encoding="utf-8")
    fn = script[
        script.index("installer_enable_rank_schema() {") : script.index(
            "\n}\n", script.index("installer_enable_rank_schema() {")
        )
        + 3
    ]
    subprocess.run(
        ["bash", "-c", fn + f'\nfor f in "{got}"/*.schema.yaml; do installer_enable_rank_schema "$f"; done'], check=True
    )
    for name in B.RANK_SCHEMAS:
        assert (got / name).read_bytes() == (want / name).read_bytes(), name


def _mac_transformer(tmp_path: Path, *args: str, librime: str = "1.19.0") -> subprocess.CompletedProcess:
    """跑 macos_transformer.sh: 假的 Squirrel.app 佮 Rime 資料夾, killall 佮 open 換做空指令."""
    app, rime, stubs = tmp_path / "Squirrel.app", tmp_path / "Rime", tmp_path / "bin"
    frameworks = app / "Contents" / "Frameworks"
    frameworks.mkdir(parents=True, exist_ok=True)
    (frameworks / "librime.1.dylib").write_bytes(b"\xcf\xfa\x00junk\x00" + librime.encode() + b"\x00")
    stubs.mkdir(exist_ok=True)
    for name in ("killall", "open"):
        (stubs / name).write_text("#!/bin/sh\n", encoding="utf-8")
        (stubs / name).chmod(0o755)
    if not rime.exists():
        (rime / "lua").mkdir(parents=True)
        (rime / "lua" / "phah_taibun_chain.lua").touch()
        for name in ("phah_taibun.schema.yaml", "phah_taibun_telex.schema.yaml"):
            shutil.copy(f"schema/{name}", rime / name)
    (tmp_path / "plugin.dylib").write_text("plugin", encoding="utf-8")
    env = {
        **os.environ,
        "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
        "SQUIRREL_APP": str(app),
        "RIME_DIR": str(rime),
        "SUDO": "",
        "PHAH_RANK_PLUGIN": str(tmp_path / "plugin.dylib"),
        "PHAH_RANK_MODEL": "packaging/android/phah_taibun.rank",
    }
    return subprocess.run(["bash", "scripts/macos_transformer.sh", *args], env=env, capture_output=True, text=True)


def test_macos_transformer_install_matches_other_platforms_and_uninstall_restores(tmp_path):
    from scripts import build_trime_package as B

    want = tmp_path / "want"
    B.write_rank_schema(want)
    plugin = tmp_path / "Squirrel.app/Contents/Frameworks/rime-plugins/librime-phah-rank.dylib"
    rime = tmp_path / "Rime"
    for _ in range(2):  # 重跑一擺 (鼠鬚管更新了後) 袂使掛兩擺
        done = _mac_transformer(tmp_path)
        assert done.returncode == 0, done.stderr
        for name in B.RANK_SCHEMAS:
            assert (rime / name).read_bytes() == (want / name).read_bytes(), name
    assert plugin.read_text(encoding="utf-8") == "plugin" and (rime / "phah_taibun.rank").is_file()

    done = _mac_transformer(tmp_path, "uninstall")
    assert done.returncode == 0, done.stderr
    assert not plugin.exists() and not (rime / "phah_taibun.rank").exists()
    for name in B.RANK_SCHEMAS:
        assert (rime / name).read_bytes() == Path(f"schema/{name}").read_bytes(), name


def test_macos_transformer_refuses_another_librime_without_touching_anything(tmp_path):
    done = _mac_transformer(tmp_path, librime="1.16.1")
    assert done.returncode != 0 and "1.19.0" in done.stderr
    assert not (tmp_path / "Squirrel.app/Contents/Frameworks/rime-plugins").exists()
    assert not (tmp_path / "Rime" / "phah_taibun.rank").exists()
    schema = tmp_path / "Rime" / "phah_taibun.schema.yaml"
    assert schema.read_bytes() == Path("schema/phah_taibun.schema.yaml").read_bytes()


def test_macos_scripts_brace_variables_followed_by_non_ascii_text():
    """macOS 的 bash 3.2 會共緊接全形字的 $name 算做變數名: set -u 之下腳本中途斷去, 閣回傳成功."""
    for path in ("scripts/install_macos.sh", "scripts/macos_transformer.sh"):
        assert re.findall(r"\$[A-Za-z_]\w*(?=[^\x00-\x7f])", read(path), re.ASCII) == [], path


def test_macos_transformer_and_its_plugin_build_target_the_same_librime():
    workflow = yaml.safe_load(read(".github/workflows/macos-engine.yml"))
    script = read("scripts/macos_transformer.sh")
    assert f'LIBRIME_VERSION="{workflow["env"]["LIBRIME_VERSION"]}"' in script
