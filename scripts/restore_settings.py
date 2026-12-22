"""Seed writable shell/editor files and maintain macOS preferences."""

import argparse
import json
import os
import plistlib
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import json5
from mac_preferences import Preferences

APPLICATIONS = Path("/Applications")
POSTSCRIPT_FONT = "MesloLGS-NF-Regular"
SHIFT_ENTER = "\x1b[13;2u"


def terminal_family(source):
    return json.loads((source / "zed-settings.json").read_text())["terminal"][
        "font_family"
    ]


def terminal_font(raw):
    """Change only the name referenced by the archived root NSFont."""
    if not raw.startswith(b"bplist00"):
        raise ValueError("Expected a binary font archive")
    archive = plistlib.loads(raw)
    if not isinstance(archive, dict) or archive.get("$archiver") != "NSKeyedArchiver":
        raise ValueError("Unknown font archive")
    objects = archive.get("$objects")
    top = archive.get("$top")
    if not isinstance(objects, list) or not isinstance(top, dict):
        raise TypeError("Missing font object table")

    def index(ref):
        if not isinstance(ref, plistlib.UID) or not 0 < ref.data < len(objects):
            raise ValueError("Invalid font reference")
        return ref.data

    root = objects[index(top.get("root"))]
    if not isinstance(root, dict):
        raise TypeError("Invalid font object")
    cls = objects[index(root.get("$class"))]
    if not isinstance(cls, dict) or cls.get("$classname") != "NSFont":
        raise ValueError("Unknown font class")
    name = index(root.get("NSName"))
    if not isinstance(objects[name], str):
        raise TypeError("Invalid font name")
    if objects[name] == POSTSCRIPT_FONT:
        return raw
    objects[name] = POSTSCRIPT_FONT
    return plistlib.dumps(archive, fmt=plistlib.FMT_BINARY)


def terminal_keybindings(profiles, default_font=None):
    """Maintain navigation, distinct Shift+Enter and the prompt font in every profile."""
    updated = {
        name: {
            **profile,
            "keyMapBoundKeys": {
                **profile.get("keyMapBoundKeys", {}),
                "$000D": SHIFT_ENTER,  # Shift+Return
                "$0003": SHIFT_ENTER,  # Shift+keypad Enter
                "~F702": "\x1bb",  # Option+Left: previous word
                "~F703": "\x1bf",  # Option+Right: next word
            },
        }
        for name, profile in profiles.items()
    }
    for name, profile in updated.items():
        # Terminal treats leading @ as a Cocoa key path and crashes looking
        # up F702/F703. Retire only the mappings we previously installed.
        keys = profile["keyMapBoundKeys"]
        for key, value in (("@F702", "\x01"), ("@F703", "\x05")):
            if keys.get(key) == value:
                del keys[key]
        raw = profile.get("Font", default_font)
        if not isinstance(raw, bytes):
            continue
        try:
            profile["Font"] = terminal_font(raw)
        except (ValueError, TypeError, OverflowError, RecursionError):
            print(f"Keeping unrecognized font archive in Terminal profile {name}")
    return updated


def state_directory(home):
    return home / ".local/state/nix-macos-config"


def backup_path(home, name):
    folder = state_directory(home) / "backups"
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return folder / f"{stamp}-{uuid.uuid4().hex[:8]}-{name}"


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def restore_agent_skills(source, home, dry_run=False):
    """Install real, writable skill copies under .agents/skills."""
    source = source / "agent-skills"

    def inventory(folder):
        if folder.is_file():
            return {Path("."): (folder.read_bytes(), folder.stat().st_mode & 0o111)}
        entries = {}
        for path in sorted(folder.rglob("*")):
            if path.is_symlink():
                raise RuntimeError(f"Skill tree contains a symlink: {path}")
            relative = path.relative_to(folder)
            if path.is_dir():
                entries[relative] = None
            elif path.is_file():
                entries[relative] = (path.read_bytes(), path.stat().st_mode & 0o111)
            else:
                raise RuntimeError(f"Unsupported skill file: {path}")
        return entries

    def backup_skill(target):
        backup = backup_path(home, f"{target.parent.parent.name[1:]}-{target.name}")
        # Preserve linked content independently of Nix GC or changes to .agents,
        # as well as the original object for rollback.
        if target.is_dir():
            shutil.copytree(
                target,
                backup.with_name(backup.name + "-contents"),
                ignore_dangling_symlinks=True,
            )
        os.replace(target, backup)
        print(f"Backup: {backup}")
        return backup

    skills = []
    for skill in sorted(source.iterdir()):
        if skill.is_symlink():
            raise RuntimeError(f"Skill tree contains a symlink: {skill}")
        if not skill.is_dir() and not skill.is_file():
            raise RuntimeError(f"Unsupported skill file: {skill}")
        skills.append((skill, inventory(skill)))

    root = home / ".agents/skills"
    for parent in (home, root.parent, root):
        if parent.is_symlink():
            raise RuntimeError(
                f"Refusing to install skills through a symlink: {parent}"
            )
        if parent.exists() and not parent.is_dir():
            raise RuntimeError(f"Expected a directory: {parent}")

    for skill, expected in skills:
        target = root / skill.name
        print(f"{'Would copy' if dry_run else 'Copying'} agent skill to {target}")
        if dry_run:
            continue
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=f".{skill.name}.", dir=root
        ) as temporary:
            staged = Path(temporary) / skill.name
            if skill.is_dir():
                shutil.copytree(skill, staged)
            else:
                shutil.copyfile(skill, staged)
            # Store sources are read-only; installed copies must be writable.
            if skill.is_dir():
                staged.chmod(0o755)
            for relative, content in expected.items():
                (staged / relative).chmod(
                    0o755 if content is None else 0o644 | content[1]
                )
            backup = None
            if target.exists() or target.is_symlink():
                backup = backup_skill(target)
            try:
                os.replace(staged, target)
            except OSError:
                if backup is not None:
                    os.replace(backup, target)
                raise


def seed_zshrc(home, dry_run=False, *, store=Path("/nix/store")):
    """Migrate the HM symlink to a writable loader; retain app/user additions."""
    target = home / ".zshrc"
    loader = b'source "$HOME/.config/zsh/nix-zshrc"\n'
    exists = target.exists() or target.is_symlink()
    managed_link = False
    if target.is_symlink():
        link = target.readlink()
        managed_link = (
            link.parent.parent == store
            and link.parent.name.endswith("-home-manager-files")
            and link.name == ".zshrc"
        )
        if not managed_link:
            raise RuntimeError(f"Refusing to replace an unmanaged symlink: {target}")
    current = target.read_bytes() if exists else b""
    if not managed_link and loader in current.splitlines(keepends=True):
        print(f"Keeping {target}")
        return
    content = (
        b"# Nix settings load first; application setup may edit this writable file.\n"
        + loader
    )
    if not managed_link:
        content += current
    print(f"{'Would restore' if dry_run else 'Restoring'} writable {target}")
    if dry_run:
        return
    if exists:
        backup = backup_path(home, "zshrc")
        # Save content independently of the old Nix generation's lifetime.
        atomic_write(backup, current)
        print(f"Backup: {backup}")
    atomic_write(target, content)


def seed_kiri(source, home, dry_run=False):
    folder = home / ".kiri"
    if folder.is_symlink():
        raise RuntimeError(f"Refusing to seed through a symlink: {folder}")
    for name, defaults in json.loads((source / "kiri.json").read_bytes()).items():
        target = folder / name
        if target.is_symlink():
            raise RuntimeError(f"Refusing to seed through a symlink: {target}")
        original = target.read_bytes() if target.exists() else None
        current = json.loads(original) if original is not None else {}
        if not isinstance(current, dict):
            raise TypeError(f"Expected a JSON object in {target}")
        updated = defaults | current
        if name == "ui.json":
            updated["termFont"] = terminal_family(source)
        if updated == current:
            continue
        print(f"{'Would seed' if dry_run else 'Seeding'} Kiri preferences in {target}")
        if dry_run:
            continue
        if original is not None:
            atomic_write(backup_path(home, f"kiri-{name}"), original)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        atomic_write(target, (json.dumps(updated) + "\n").encode())


def seed_editors(source, home, replace=False, dry_run=False, *, editor=None):
    files = json.loads((source / "editor-files.json").read_text())
    if editor is not None:
        name = f"{editor}-settings.json"
        files = {name: files[name]}
    for name, relative in files.items():
        target = home / relative
        exists = target.exists() or target.is_symlink()
        if exists and not replace:
            print(f"Keeping {target}")
            continue
        print(f"{'Would restore' if dry_run else 'Restoring'} {target}")
        if dry_run:
            continue
        content = (source / name).read_bytes()
        if exists:
            backup = backup_path(home, target.name)
            # Back up symlinks themselves; never write through them.
            shutil.copy2(target, backup, follow_symlinks=False)
            print(f"Backup: {backup}")
            atomic_write(target, content)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                with target.open("xb") as stream:
                    stream.write(content)
            except FileExistsError:
                print(f"Keeping newly created {target}")


def check_settings_target(home, target):
    # macOS itself aliases /var to /private/var, so check only inside home.
    for path in (target, *target.parents):
        if path.is_symlink():
            raise RuntimeError(f"Refusing to write settings through a symlink: {path}")
        if path == home:
            return
    raise ValueError(f"Settings outside home: {target}")


def save_settings(
    home, target, original, content, backup_name, dry_run, *, setting="font"
):
    print(f"{'Would repair' if dry_run else 'Repairing'} {setting} in {target}")
    if dry_run:
        return
    check_settings_target(home, target)
    if (target.read_bytes() if target.exists() else None) != original:
        raise RuntimeError(f"File changed during {setting} repair; retry: {target}")
    if original is not None:
        backup = backup_path(home, backup_name)
        atomic_write(backup, original)
        print(f"Backup: {backup}")
    atomic_write(target, content)


def editor_settings_paths(source, home):
    files = json.loads((source / "editor-files.json").read_text())
    return {
        "code": home / files["code-settings.json"],
        "vscodium": home / "Library/Application Support/VSCodium/User/settings.json",
        "zed": home / files["zed-settings.json"],
    }


def repair_editor_files(targets, repair):
    """Attempt every editor and profile before reporting any failures."""
    failures = []
    for editor, target in targets:
        try:
            repair(editor, target)
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            failures.append((editor, target, error))
    if len(failures) == 1:
        raise failures[0][2]
    if failures:
        raise RuntimeError(
            "\n".join(
                f"{editor}: {target}: {error}" for editor, target, error in failures
            )
        )


def restore_editor_fonts(source, home, dry_run=False):
    """Use VS Code's terminal keys in both distributions, without cloning other settings."""
    repair_editor_files(
        editor_settings_paths(source, home).items(),
        lambda editor, target: restore_editor_font(
            source, home, target, editor, dry_run
        ),
    )


def restore_editor_font(source, home, target, editor, dry_run):
    name = "zed-settings.json" if editor == "zed" else "code-settings.json"
    check_settings_target(home, target)
    if not target.exists() and not (
        editor == "vscodium" and (APPLICATIONS / "VSCodium.app").is_dir()
    ):
        print(f"Skipping missing editor settings: {target}")
        return
    original = target.read_bytes() if target.exists() else None
    settings = (
        {}
        if original is None
        else json5.loads(original.decode(), allow_duplicate_keys=False)
    )
    if not isinstance(settings, dict):
        # Invalid file content, not an invalid caller argument type.
        raise ValueError(f"Expected an object in {target}")  # noqa: TRY004
    seed = json.loads((source / name).read_text())
    if editor != "zed":
        key = "terminal.integrated.fontFamily"
        profiles_key = "workbench.settings.applyToAllProfiles"
        profiles = settings.get(profiles_key, [])
        if not isinstance(profiles, list) or not all(
            isinstance(item, str) for item in profiles
        ):
            raise ValueError(f"Expected a string array for {profiles_key} in {target}")
        if settings.get(key) == seed[key] and key in profiles:
            return
        settings[key] = seed[key]
        settings[profiles_key] = profiles + ([key] if key not in profiles else [])
    else:
        terminal = settings.get("terminal", {})
        if not isinstance(terminal, dict):
            raise ValueError(f"Expected a terminal object in {target}")
        font = seed["terminal"]["font_family"]
        if terminal.get("font_family") == font:
            return
        settings["terminal"] = {**terminal, "font_family": font}
    content = (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode()
    save_settings(home, target, original, content, f"{editor}-settings.json", dry_run)


def restore_android_studio_fonts(source, home, dry_run=False):
    """Only touch the dedicated terminal settings for the installed IDE version."""
    info = APPLICATIONS / "Android Studio.app/Contents/Resources/product-info.json"
    if not info.is_file():
        return
    directory = json.loads(info.read_bytes()).get("dataDirectoryName")
    if (
        not isinstance(directory, str)
        or not directory.startswith("AndroidStudio")
        or Path(directory).name != directory
    ):
        raise ValueError("Invalid Android Studio settings directory")
    target = (
        home
        / "Library/Application Support/Google"
        / directory
        / "options/terminal-font.xml"
    )
    check_settings_target(home, target)
    # The IDE uses an absent version directory to trigger first-launch import.
    if not target.parent.is_dir() or (target.parent.parent / "migrate.config").exists():
        print(f"Deferring terminal font until {directory} finishes initial setup")
        return
    original = target.read_bytes() if target.exists() else None
    try:
        root = (
            ET.Element("application")
            if original is None
            else ET.fromstring(
                original,
                parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)),
            )
        )
    except ET.ParseError as error:
        raise ValueError(f"Malformed settings in {target}") from error
    components = root.findall("./component[@name='TerminalFontOptions']")
    if root.tag != "application" or len(components) > 1:
        raise ValueError(f"Unexpected settings in {target}")
    component = (
        components[0]
        if components
        else ET.SubElement(root, "component", name="TerminalFontOptions")
    )
    options = component.findall("./option[@name='FONT_FAMILY']")
    if len(options) > 1:
        raise ValueError(f"Duplicate font family in {target}")
    option = (
        options[0]
        if options
        else ET.SubElement(component, "option", name="FONT_FAMILY")
    )
    family = terminal_family(source)
    if option.get("value") == family:
        return
    option.set("value", family)
    ET.indent(root)
    save_settings(
        home,
        target,
        original,
        ET.tostring(root, encoding="utf-8") + b"\n",
        target.name,
        dry_run,
    )


def restore_xcode_fonts(home, preferences, dry_run=False):
    """Keep source styles intact and never modify Xcode's signed built-in themes."""
    builtins = (
        APPLICATIONS
        / "Xcode.app/Contents/SharedFrameworks/DVTUserInterfaceKit.framework/Resources/FontAndColorThemes"
    )
    if not builtins.is_dir():
        return
    folder = home / "Library/Developer/Xcode/UserData/FontAndColorThemes"
    domain = "com.apple.dt.Xcode"
    settings = preferences.read(domain)
    updates = {}
    for key, mode in (
        ("XCFontAndColorCurrentTheme", "Light"),
        ("XCFontAndColorCurrentDarkTheme", "Dark"),
    ):
        name = settings.get(key, f"Default ({mode}).xccolortheme")
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or not name.endswith(".xccolortheme")
        ):
            raise ValueError(f"Invalid Xcode theme name for {mode}")
        target = folder / name
        check_settings_target(home, target)
        if target.is_file():
            original = target.read_bytes()
            theme = plistlib.loads(original)
        else:
            if not (builtins / name).is_file():
                print(f"Skipping unavailable Xcode theme: {name}")
                continue
            theme = plistlib.loads((builtins / name).read_bytes())
            original = None
        if not isinstance(theme, dict):
            raise TypeError(f"Invalid Xcode theme: {name}")
        changed = False
        for field, value in theme.items():
            if field.startswith("DVTConsole") and field.endswith("TextFont"):
                if not isinstance(value, str):
                    raise TypeError(f"Invalid console font in {name}")
                family, separator, size = value.rpartition(" - ")
                if not separator or not size:
                    raise ValueError(f"Unrecognized console font in {name}")
                if family != POSTSCRIPT_FONT:
                    theme[field] = POSTSCRIPT_FONT + separator + size
                    changed = True
        if not changed:
            continue
        content = plistlib.dumps(theme)
        if original is None:
            # Reuse our exact copy on retry, but leave customized copies untouched.
            number = 1
            while True:
                suffix = "" if number == 1 else f" ({number})"
                target = (
                    folder / f"MesloLGS NF - {Path(name).stem}{suffix}.xccolortheme"
                )
                check_settings_target(home, target)
                if not target.exists():
                    break
                if target.is_file() and target.read_bytes() == content:
                    original = content
                    break
                number += 1
            updates[key] = target.name
            if original == content:
                continue
        save_settings(home, target, original, content, target.name, dry_run)
    if updates and not dry_run:
        atomic_write(
            backup_path(home, "xcode.plist"),
            plistlib.dumps(settings, fmt=plistlib.FMT_BINARY),
        )
        preferences.write(domain, updates)


def restore_gitkraken_fonts(source, home, dry_run=False):
    """Maintain the terminal font in existing GitKraken profiles only."""
    profiles = home / ".gitkraken/profiles"
    # Apply on every activation, even while GitKraken is open, as requested.
    # Its in-memory profile can still overwrite this setting when saved.
    for parent in (home, profiles.parent, profiles):
        if parent.is_symlink():
            raise RuntimeError(
                f"Refusing to write terminal font through a symlink: {parent}"
            )
    if not profiles.exists():
        return
    # GitKraken quotes font option values containing spaces and compares them
    # literally at startup. An unquoted MesloLGS NF is reset to the default
    # (Menlo), even though it is a valid CSS font family and is installed.
    font = json.dumps(terminal_family(source), ensure_ascii=False)
    pending = []
    for folder in sorted(profiles.iterdir()):
        if folder.is_symlink():
            raise RuntimeError(
                f"Refusing to write terminal font through a symlink: {folder}"
            )
        if not folder.is_dir():
            continue
        target = folder / "profile"
        if target.is_symlink():
            raise RuntimeError(
                f"Refusing to write terminal font through a symlink: {target}"
            )
        if not target.exists():
            continue
        original = target.read_bytes()
        settings = json5.loads(original.decode(), allow_duplicate_keys=False)
        if not isinstance(settings, dict) or not isinstance(
            settings.get("cli", {}), dict
        ):
            # Invalid file content, not an invalid caller argument type.
            raise ValueError(f"Expected profile and cli objects in {target}")  # noqa: TRY004
        cli = settings.get("cli", {})
        if cli.get("fontFamily") == font:
            continue
        settings["cli"] = {**cli, "fontFamily": font}
        content = (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode()
        pending.append((target, original, content))
    for target, original, content in pending:
        print(f"{'Would repair' if dry_run else 'Repairing'} terminal font in {target}")
        if dry_run:
            continue
        if target.read_bytes() != original:
            raise RuntimeError(f"Profile changed during font repair; retry: {target}")
        backup = backup_path(home, "gitkraken-profile.json")
        atomic_write(backup, original)
        print(f"Backup: {backup}")
        atomic_write(target, content)


def restore_editor_keybindings(source, home, dry_run=False):
    """Send the same Shift+Enter sequence in managed editor terminals."""

    def repair(editor, target):
        restore_editor_keybinding(home, target, editor, dry_run)

    def repair_profiles(editor, settings):
        folder = settings.parent
        if editor == "zed":
            repair(editor, folder / "keymap.json")
            return
        profiles = folder / "profiles"
        check_settings_target(home, profiles)
        folders = [folder, *sorted(profiles.glob("*/"))]
        repair_editor_files(
            ((editor, path / "keybindings.json") for path in folders), repair
        )

    repair_editor_files(editor_settings_paths(source, home).items(), repair_profiles)


def restore_editor_keybinding(home, target, editor, dry_run):
    check_settings_target(home, target)
    if not target.parent.exists() and not (
        editor == "vscodium" and (APPLICATIONS / "VSCodium.app").is_dir()
    ):
        return
    original = target.read_bytes() if target.exists() else None
    settings = (
        json5.loads(original.decode(), allow_duplicate_keys=False)
        if original is not None
        else []
    )
    if not isinstance(settings, list) or not all(
        isinstance(item, dict) for item in settings
    ):
        raise ValueError(f"Expected an array of key binding objects in {target}")
    if editor == "zed":
        binding = {
            "context": "Terminal",
            "bindings": {"shift-enter": ["terminal::SendText", SHIFT_ENTER]},
        }
    else:
        binding = {
            "key": "shift+enter",
            "command": "workbench.action.terminal.sendSequence",
            "args": {"text": SHIFT_ENTER},
            "when": "terminalFocus",
        }
    # Last matching user rule wins. Preserve unrelated shortcuts and contexts.
    if settings and settings[-1] == binding:
        return
    settings = [item for item in settings if item != binding] + [binding]
    content = (json.dumps(settings, indent=2, ensure_ascii=False) + "\n").encode()
    save_settings(
        home,
        target,
        original,
        content,
        f"{editor}-{target.name}",
        dry_run,
        setting="terminal Shift+Enter",
    )


def dock_entries(items, applications=Path("/Applications")):
    entries = []
    for item in items:
        original = Path(item["path"])
        candidates = [original]
        if item["managed"]:
            candidates.insert(0, applications / original.name)
        selected = next((path for path in candidates if path.exists()), None)
        if selected is None:
            print(f"Skipping missing app: {item['name']} ({original})")
            continue
        entries.append(
            {
                "tile-data": {
                    "file-data": {
                        "_CFURLString": selected.as_uri() + "/",
                        "_CFURLStringType": 15,
                    },
                    "file-label": item["name"],
                    "file-type": 41,
                },
                "tile-type": "file-tile",
            }
        )
    return entries


def restore_finder(source, home, preferences, dry_run=False):
    """Maintain icon arrangement without replacing unrelated view settings."""
    arrangement = json.loads((source / "desktop.json").read_text())[
        "finderIconArrangement"
    ]
    domain = "com.apple.finder"
    current = preferences.read(domain)
    updates = {}
    for key in ("DesktopViewSettings", "StandardViewSettings"):
        view = current.get(key, {})
        if not isinstance(view, dict):
            raise TypeError(f"Expected a dictionary in Finder {key}")
        icons = view.get("IconViewSettings", {})
        if not isinstance(icons, dict):
            raise TypeError(f"Expected a dictionary in Finder {key}.IconViewSettings")
        if icons.get("arrangeBy") != arrangement:
            updates[key] = {
                **view,
                "IconViewSettings": {**icons, "arrangeBy": arrangement},
            }
    if not updates:
        return
    print(
        f"{'Would set' if dry_run else 'Setting'} Finder icon arrangement: {arrangement}"
    )
    if dry_run:
        return
    backup = backup_path(home, "finder.plist")
    atomic_write(backup, plistlib.dumps(current, fmt=plistlib.FMT_BINARY))
    print(f"Backup: {backup}")
    preferences.write(domain, updates)
    print("Finder preferences saved; relaunch Finder or log out/in to reload them.")


def restore_desktop(
    component,
    source,
    home,
    preferences,
    once=False,
    dry_run=False,
    applications=Path("/Applications"),
):
    if component == "ghostty":
        if not (applications / "Ghostty.app/Contents/MacOS/ghostty").is_file():
            print("Skipping default terminal selection until Ghostty is installed")
            return
        target = "com.mitchellh.ghostty"
        previous = preferences.shell_handler()
        if previous == target:
            return
        print(
            f"{'Would select' if dry_run else 'Selecting'} Ghostty for Unix executables"
        )
        if dry_run:
            return
        backup = backup_path(home, "shell-handler.txt")
        atomic_write(backup, (previous + "\n").encode())
        print(f"Backup: {backup}")
        preferences.set_shell_handler(target)
        if preferences.shell_handler() != target:
            raise RuntimeError("macOS did not select Ghostty as the shell handler")
        return
    marker = state_directory(home) / f"{component}-restored"
    keep_snapshot = once and marker.exists()
    if keep_snapshot and component != "terminal":
        print(f"Keeping previously restored {component}")
        return
    domain = {"dock": "com.apple.dock", "terminal": "com.apple.Terminal"}[component]
    current = preferences.read(domain)
    if component == "dock":
        items = json.loads((source / "dock.json").read_text())
        entries = dock_entries(items, applications)
        if not entries:
            raise RuntimeError(
                "No Dock applications found; preferences and completion marker unchanged"
            )
        updates = {"persistent-apps": entries}
    elif keep_snapshot:
        captured = plistlib.loads((source / "terminal.plist").read_bytes())
        profiles = terminal_keybindings(
            current.get("Window Settings", {}),
            captured["Window Settings"]["Basic"]["Font"],
        )
        if profiles == current.get("Window Settings", {}):
            print(
                "Keeping previously restored terminal; fonts and key bindings are current"
            )
            return
        updates = {"Window Settings": profiles}
    else:
        updates = plistlib.loads((source / "terminal.plist").read_bytes())
        updates["Window Settings"] = terminal_keybindings(
            {
                **current.get("Window Settings", {}),
                **updates["Window Settings"],
            },
            updates["Window Settings"]["Basic"]["Font"],
        )
    print(f"{'Would restore' if dry_run else 'Restoring'} {component}")
    if dry_run:
        return
    backup = backup_path(home, f"{component}.plist")
    atomic_write(backup, plistlib.dumps(current, fmt=plistlib.FMT_BINARY))
    print(f"Backup: {backup}")
    preferences.write(domain, updates)
    # Persist the marker only after a successful preference write. Missing Dock
    # apps are reported but do not prevent restoring the apps that are present.
    atomic_write(marker, b"Restored; use mac-config-restore to reapply explicitly.\n")
    if component == "dock":
        subprocess.run(["/usr/bin/killall", "Dock"], check=False, capture_output=True)
    else:
        print(
            "Terminal preferences saved; existing windows are left open. Reopen Terminal to reload."
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "component",
        choices=[
            "agent-skills",
            "zshrc",
            "editors",
            "editor-fonts",
            "android-studio-fonts",
            "xcode-fonts",
            "gitkraken-fonts",
            "editor-keybindings",
            "kiri",
            "finder",
            "dock",
            "ghostty",
            "terminal",
            "all",
        ],
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "settings",
    )
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument(
        "--once",
        action="store_true",
        help="Skip previously restored Dock/Terminal preferences",
    )
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="Back up and replace existing editor files",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    dry_run = args.dry_run or bool(os.environ.get("DRY_RUN"))
    if os.geteuid() == 0 and not dry_run:
        parser.error("Run as the configured user, not root")
    components = (
        [
            "editors",
            "editor-fonts",
            "android-studio-fonts",
            "xcode-fonts",
            "gitkraken-fonts",
            "editor-keybindings",
            "kiri",
            "finder",
            "dock",
            "ghostty",
            "terminal",
        ]
        if args.component == "all"
        else [args.component]
    )
    failed = False
    preferences = None
    for component in components:
        try:
            if component == "agent-skills":
                restore_agent_skills(args.source, args.home, dry_run)
            elif component == "zshrc":
                seed_zshrc(args.home, dry_run)
            elif component == "kiri":
                seed_kiri(args.source, args.home, dry_run)
            elif component == "editors":
                seed_editors(args.source, args.home, args.replace_existing, dry_run)
            elif component == "editor-fonts":
                restore_editor_fonts(args.source, args.home, dry_run)
            elif component == "android-studio-fonts":
                restore_android_studio_fonts(args.source, args.home, dry_run)
            elif component == "xcode-fonts":
                restore_xcode_fonts(args.home, Preferences(), dry_run)
            elif component == "gitkraken-fonts":
                restore_gitkraken_fonts(args.source, args.home, dry_run)
            elif component == "editor-keybindings":
                restore_editor_keybindings(args.source, args.home, dry_run)
            else:
                if preferences is None:
                    preferences = Preferences()
                if component == "finder":
                    restore_finder(args.source, args.home, preferences, dry_run)
                else:
                    restore_desktop(
                        component,
                        args.source,
                        args.home,
                        preferences,
                        args.once,
                        dry_run,
                    )
        except (OSError, ValueError, TypeError, RuntimeError) as error:
            print(f"Failed to restore {component}: {error}")
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
