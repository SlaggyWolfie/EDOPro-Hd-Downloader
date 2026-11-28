# Build and distribution

Build from the source tree using Python 3.12 and the pinned build requirements. PyInstaller packages the interpreter and dependencies with the downloader. Build separately on each target OS and architecture. A Windows build produces an `.exe`, and macOS and Linux builds produce native executables. For Linux, build on the oldest distribution you plan to support and test it on your intended targets. [PyInstaller manual](https://www.pyinstaller.org/en/stable/) · [PyInstaller Linux compatibility](https://www.pyinstaller.org/en/stable/usage.html#making-linux-apps-forward-compatible)

## Windows PowerShell

Run from the repository root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest
.\.venv\Scripts\python.exe -m PyInstaller --clean --onefile --name EDOPro-HD-Downloader --icon assets/plasma-magnum.png main.py
```

The executable is `dist/EDOPro-HD-Downloader.exe`. To use it with EDOPro, open PowerShell in the EDOPro directory and run the executable by its absolute path. For example, use `& "C:\path\to\fork\dist\EDOPro-HD-Downloader.exe"`. Its working directory determines where it finds decks and writes images and state.

## macOS and Linux

Run the same steps from the repository root with the native Python interpreter.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python -m pip check
.venv/bin/python -m unittest
.venv/bin/python -m PyInstaller --clean --onefile --name EDOPro-HD-Downloader main.py
```

Run the resulting `dist/EDOPro-HD-Downloader` by its absolute path from the EDOPro directory. To test whether PyInstaller has collected the right files, first try `--onedir` in place of `--onefile` and run the executable from its generated directory. Test the package on a clean machine or VM of the intended platform before distributing it.

## Choose how to run or share it

- **For your own use**, run `main.py` from a trusted Git tag in a project-local virtual environment with `requirements.txt`. This runs the source you can inspect and avoids a separate packaging step. Run it as a regular user.
- **For people without Python**, share a build from the same tagged commit for their OS and architecture. Smoke-test `/help` and `/exit` in a disposable working directory. Ship the executable, the MIT license and applicable dependency notices, and a link to the tagged source. Publish SHA-256 checksums alongside the artifacts and sign builds if you have a signing identity. Checksums help recipients verify the file against the published build.
- Keep your `deck`, `pics`, `art_variants.json`, and `hd_downloader.sqlite3` out of distribution archives. Recipients can download their own images and keep their local settings.

## Artwork icon

The Windows executable embeds cropped Conduction Warrior Plasma Magnum artwork. The PNG can also be used as a desktop launcher icon. macOS and Linux command-line binaries do not embed a desktop icon. PyInstaller supports macOS icons for app bundles. The Yu-Gi-Oh! card artwork belongs to its respective rights holders and is separate from the downloader's MIT-licensed code. [Artwork source on YGOPRODeck](https://images.ygoprodeck.com/images/cards_cropped/47247792.jpg) · [PyInstaller icon options](https://pyinstaller.org/en/stable/usage.html)
