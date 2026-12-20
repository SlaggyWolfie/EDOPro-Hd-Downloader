# Build and distribution

Build from the source tree using Python 3.12 and the pinned build requirements. PyInstaller packages the interpreter and dependencies with the downloader. Build separately on each target OS and architecture. A Windows build produces an `.exe`, and macOS and Linux builds produce native executables. For Linux, build on the oldest distribution you plan to support and test it on your intended targets. [PyInstaller manual](https://www.pyinstaller.org/en/stable/) · [PyInstaller Linux compatibility](https://www.pyinstaller.org/en/stable/usage.html#making-linux-apps-forward-compatible)

## Windows PowerShell

Run from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt -e .
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m PyInstaller --clean EDOPro-HD-Downloader.spec
```

The executable is `dist/edopro-hd-downloader.exe`. Keep it in a folder where you can write files. It creates its config beside the executable. Place the executable beside `EDOPro.exe` to use the default layout. If the executable lives elsewhere, set `edopro_directory` in the config. [Local files and configuration](usage.md#local-files-and-configuration)

## macOS and Linux

Run the same steps from the repository root with the native Python interpreter.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-build.txt -e .
.venv/bin/python -m pip check
.venv/bin/python -m unittest discover -s tests
.venv/bin/python -m PyInstaller --clean EDOPro-HD-Downloader.spec
```

Keep the resulting `dist/edopro-hd-downloader` in a writable folder. Its config and default state directory are created beside it. Set `edopro_directory` to the game directory when the executable lives elsewhere. Test the package on a clean machine or VM of the intended platform before distributing it.

## Choose how to run or share it

- **For your own use**, install the project from a trusted checkout with `python -m pip install -e .` in a local virtual environment, then use `python -m edopro_hd_downloader`. This runs the source you can inspect and avoids a separate packaging step. Run it as a regular user.
- **For people without Python**, share a build from the same tagged commit for their OS and architecture. Smoke-test `help` and `exit` using a copy of the executable in a disposable directory. Ship the executable, the MIT license and applicable dependency notices, and a link to the tagged source. Publish SHA-256 checksums alongside the artifacts and sign builds if you have a signing identity. Checksums help recipients verify the file against the published build.
- Keep your `deck`, `pics`, `art_variants.json`, `hd_downloader.sqlite3`, and your generated TOML config out of distribution archives. Recipients can download their own images and keep their local settings.

## Artwork icon

PyInstaller reads `EDOPro-HD-Downloader.spec` at build time. The executable embeds the verified artwork manifest but runs without the spec, without a separate copy of the manifest, and without the source tree. The user-editable TOML config lives beside the executable and is generated on first launch.

The Windows executable embeds cropped Conduction Warrior Plasma Magnum artwork. The PNG can also be used as a desktop launcher icon. macOS and Linux command-line binaries do not embed a desktop icon. PyInstaller supports macOS icons for app bundles. The Yu-Gi-Oh! card artwork belongs to its respective rights holders and is separate from the downloader's MIT-licensed code. [Artwork source on YGOPRODeck](https://images.ygoprodeck.com/images/cards_cropped/47247792.jpg) · [PyInstaller icon options](https://pyinstaller.org/en/stable/usage.html)

## Release checklist

1. Confirm the release version, update the version constant and README heading, and add the changelog entry. For a minor release, summarize changes since the preceding minor release, including intervening patches.
2. Run the tests from the release commit, build using the project spec, and smoke-test the executable in a disposable directory. Confirm the version banner, command help, and unattended execution.
3. Push the release commit to the fork and push a bare version tag pointing at that commit, such as `3.10.0`.
4. Run **Build Windows release** from the repository’s Actions tab with the tag as input. The workflow tests and builds the tagged source on Windows and stages a draft with the executable and its SHA-256 checksum. A locally tested build from the same commit can be attached manually with its checksum.
5. Review the draft, add the release notes, and publish. Verify that the release is public and both assets download correctly. Keep prior tags and releases in place.
6. For a maintainer installation, replace only `C:/ProjectIgnis/edopro-hd-downloader.exe`. Check the installed executable’s version and hash, then run the changed command with the existing config. Do not include the local config, database, image library, or logs in release assets.

To generate the checksum for a local Windows build:

```powershell
$exe = Get-Item dist/edopro-hd-downloader.exe
$hash = (Get-FileHash $exe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($exe.Name)" | Set-Content -Encoding ascii "$($exe.FullName).sha256"
```

Use the workflow’s validation-only option to test packaging without staging a release.
