# VSCodium

Settings, keybindings and the extension list live in `config/`

- `local sync`: repo -> local
- `repo sync`: local -> repo

Sync everything or pick one target at a time

| Command | What it does |
| --- | --- |
| `install` | Install from a local archive |
| `upgrade` (Windows, macOS) | Download and verify the latest stable ZIP, back up the old app and replace it |
| `remove` | Remove the selected installation |
| `local sync settings` / `repo sync settings` | Just `settings.json` |
| `local sync keybindings` / `repo sync keybindings` | Just `keybindings.json` |
| `local sync extensions` | Install missing IDs from `config/extensions.txt`, keep extra local extensions |
| `repo sync extensions` | Replace `config/extensions.txt` with sorted, unique installed IDs. No extensions installed? This writes an empty file |
| `update extensions` | Check Open VSX and install newer or missing extensions. Windows also accepts `update extension` |

## Installer entry points

On Linux and macOS, use `./install.sh --archive FILE --dir PARENT` or `./install.sh --uninstall --path PATH`. The launcher selects the platform script below. Keep both files together. The original scripts still handle sync and upgrade.

`--dir` appends `vscodium` on Linux or `VSCodium.app` on macOS. If the last component already matches, choose the final location before confirming. `--path` is exact. For automation use `--yes`, which always appends the name to `--dir`.

Windows uses `-Dir`, `-Path` and `-Yes` with `windows-vscodium.ps1`. The appended folder is `VSCodium`.

## Linux

```bash
bash ./unix-vscodium.sh install --archive /tmp/VSCodium-linux-x64.tar.gz --path ~/cargo/bin/vscodium

# repo into local
bash ./unix-vscodium.sh local sync
bash ./unix-vscodium.sh local sync settings
bash ./unix-vscodium.sh local sync extensions

# local into repo
bash ./unix-vscodium.sh repo sync
bash ./unix-vscodium.sh repo sync extensions
bash ./unix-vscodium.sh repo sync keybindings

bash ./unix-vscodium.sh update extensions --check
bash ./unix-vscodium.sh update extensions

bash ./unix-vscodium.sh remove --path ~/cargo/bin/vscodium
```

`install` creates `~/.local/bin/codium` and a desktop entry

- `local sync` links settings and keybindings from this repo into `${XDG_CONFIG_HOME:-~/.config}/VSCodium/User/`
    - Keep matching local links. Turn repo links into regular files first to avoid cycles
- `repo sync` copies the files back, following source links and replacing destination links without writing through them
- Check the output for each backup: `/tmp/vscodium-<filename>.backup.*` for replaced files and links

Set `CODIUM_BIN` to pick another CLI. The updater uses `~/.vscode-oss/extensions` unless you pass `--extensions-dir DIR`

## macOS (Apple Silicon)

Install, upgrade and extension updates need Python 3 + the standard macOS command-line tools.
Close VSCodium before replacing or removing the app

```bash
bash ./mac-vscodium.sh install --archive ~/Downloads/VSCodium-darwin-arm64.zip
bash ./mac-vscodium.sh upgrade --check
bash ./mac-vscodium.sh upgrade
bash ./mac-vscodium.sh local sync
bash ./mac-vscodium.sh local sync settings
bash ./mac-vscodium.sh local sync settings --link
bash ./mac-vscodium.sh local sync extensions
bash ./mac-vscodium.sh repo sync keybindings
bash ./mac-vscodium.sh repo sync extensions
bash ./mac-vscodium.sh update extensions --check
bash ./mac-vscodium.sh update extensions
bash ./mac-vscodium.sh remove
```

### app

- `install`: arm64 ZIP -> `/Applications/VSCodium.app`, or pass `--path APP`
- `install --force`: keep the old app next to the new one as a backup
- `upgrade --check`: check only
- `upgrade`: verify SHA-256, version and architecture of the latest stable arm64 ZIP, keep the old app as a backup
- `remove`: move the app to a backup in the same directory. Move it back to restore

If the app has a sibling `codium-portable-data` directory, the script uses its settings and extensions and keeps it intact.
In portable mode VSCodium itself overrides a custom extension directory

To change paths, use `--user-dir DIR`, `--extensions-dir DIR`, `--codium-bin FILE` or `CODIUM_BIN`

### sync

`local sync` copies settings and keybindings to `~/Library/Application Support/VSCodium/User/`, `repo sync` copies them back.
The Linux paths and literal keyboard modifiers come along as-is

Matching files stay put. Differing destination files and symlinks go into a unique temp directory before replacement

Add `--link` when syncing settings or keybindings locally to edit the repo files directly through symlinks.
Move the repo and the links break

`local sync extensions` verifies the install. If the gallery explicitly reports an ID as missing, skip it.
Other failures give a nonzero exit status after trying the remaining IDs

`update extensions` looks for `darwin-arm64` or universal packages

Run `bash tests/mac-vscodium.sh` on Apple Silicon macOS to test with isolated fixtures

## Windows (PowerShell 5.1+)

Close this copy of VSCodium before replacing, upgrading or removing it.
Use `-WhatIf` to preview changes without writing files or installing extensions

```powershell
.\windows-vscodium.ps1 install -Archive C:\Downloads\VSCodium-win32-x64.zip
.\windows-vscodium.ps1 upgrade
.\windows-vscodium.ps1 local sync
.\windows-vscodium.ps1 local sync settings
.\windows-vscodium.ps1 local sync settings -Link
.\windows-vscodium.ps1 local sync extensions
.\windows-vscodium.ps1 repo sync
.\windows-vscodium.ps1 repo sync keybindings
.\windows-vscodium.ps1 repo sync extensions
.\windows-vscodium.ps1 update extensions -Check
.\windows-vscodium.ps1 update extensions
.\windows-vscodium.ps1 remove -Path C:\Apps\VSCodium
```

### install / remove

`install` uses a local ZIP, portable by default in `%APPDATA%\Apps\VSCodium`. Change the directory with `-Path`

- `install -Force`: keep a timestamped backup, copy the old portable data into the new installation
- `remove`: move the installation to a timestamped backup. Move it back to the original path to restore

### upgrade

Same default path, `%APPDATA%\Apps\VSCodium`.
Run `upgrade -WhatIf` to see what's available without downloading or replacing anything

1. Check [official VSCodium GitHub releases](https://github.com/VSCodium/vscodium/releases/latest). Already on this version or newer? Skip the download
2. Detect the installed app's architecture, download the matching ZIP into a unique `%TEMP%\vscodium-upgrade-*` directory
3. Verify SHA-256, extract and verify the app there, then replace the installation
4. Keep a timestamped backup and preserve portable settings and extensions in `data`. Clean up temporary downloads on success

Sharing or lock violations get up to four retries with short delays

If it fails, check the operation and target in the error. The download and staging directories stay around for debugging or a manual `install -Archive ZIP -Force` retry.
A cleanup warning after replacement still means the upgrade succeeded

### sync

By default both directions copy settings and keybindings into regular files. No symlink privileges needed

Destination links get backed up and replaced, so running `local sync` again without `-Link` gives you independent files.
Unchanged regular files stay put. Check the output for each backup: `%TEMP%\vscodium-<filename>.backup.*`

To edit the repo files directly, add `-Link` to `local sync`, `local sync settings` or `local sync keybindings`.
Moving or deleting the repo breaks the links

- Use PowerShell 7 + Windows Developer Mode, or run PowerShell as administrator ([New-Item symbolic link requirements](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/new-item#example-7-create-a-symbolic-link-to-a-file-or-folder))
- Turn repo source links into regular files first to avoid cycles, keep matching local links
- Create links before replacing local files so a permissions error leaves the originals intact
- No `-Link` for exports or extension-only sync

Old aliases still work

- `sync`: repo -> local, all targets
- `sync setting`: repo -> local, settings + keybindings. Both this and `sync` accept `-Link`
- `sync extension [-Export]`: install extensions, or export installed IDs with `sync extension -Export`

### extensions

Sync and updates use the same CLI lookup and portable directory detection

- `-CodiumBin 'C:\path\to\VSCodium\bin\codium.cmd'` to pick an installation
- `-UserDir DIR` for settings
- `-ExtensionsDir DIR` for extensions. Portable installs use `data/extensions`, standard installs use `~/.vscode-oss/extensions` or `VSCODE_EXTENSIONS`

`local sync extensions` leaves installed IDs alone, including private ones, and tries every missing ID. An empty list is fine

If the CLI explicitly says the configured gallery can't find an extension, warn and skip it without failing.
For a private extension you may have to install the VSIX manually

Other install or verification errors give exit code 1 after trying the remaining IDs. Check the summary for installed and skipped counts.
`repo sync extensions` backs up the repo list if it changes

The updater picks `win32-x64`, `win32-arm64` or `win32-ia32` based on VSCodium's architecture, falls back to universal packages and checks the VSIX target platform

## update extensions

Auto updates are off in the shared settings: `extensions.autoUpdate: "off"`, `extensions.autoCheckUpdates: false`

Run `update extensions` on Linux or macOS, `update extension` on Windows. Reload VSCodium afterwards.
To just check, add `--check` on macOS or Linux, `-Check` on Windows

- Compare actual installed versions, skip incompatible versions, never downgrade
- Check the VSIX identity and verify the installed version. If installation fails, restore the previous extension files and index
- Report unavailable extensions, check the rest and exit with code 1 if any were unavailable
- Windows and macOS keep going after other per-extension failures too. Linux stops on install failure

Edit `config/extensions.txt`. The Linux updater adds new IDs to `config/extensions.json`, removes deleted ones and keeps known URLs and versions.
`--check` leaves the manifest alone, as do the Windows and macOS updaters
