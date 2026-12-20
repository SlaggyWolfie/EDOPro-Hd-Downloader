# EDOPro HD Downloader contributor instructions

## Repository and releases

- Commit completed project changes, keeping distinct version bumps in separate commits. Build and install the updated executable in the maintainer’s `C:/ProjectIgnis` folder for local verification. Preserve the existing config and verify the installed version and affected command.

- Work in the Silly fork. NiiMiyo's repository is upstream. Keep package code under `src/edopro_hd_downloader` and tests under `tests`.
- Use semantic versioning. Use patch bumps for versioned incremental changes. The maintainer chooses when to make and tag a minor release. Tiny changes may be version-neutral. Update the version constant, README heading, and changelog together when bumping.
- Keep the README focused on the project, licensing, installation, and quick usage. Put details in `docs/` and release history in `CHANGELOG.md`. Minor release notes cover changes since the preceding minor release. The first fork release covers changes since upstream.
- Test with `PYTHONPATH=src` and `python -m unittest discover -s tests -q`. Build Windows with `python -m PyInstaller --noconfirm EDOPro-HD-Downloader.spec`. Use the spec so the Plasma Magnum icon is embedded. The Windows workflow supports validation-only builds and stages a checksum with the release executable. The spec is a build input. An installed executable must load its bundled verified scan manifest on its own.

## Runtime and commands

- The Windows executable is `edopro-hd-downloader.exe`. Its sibling TOML is `edopro-hd-downloader-config.toml`. Resolve relative paths beside the config. Downloader state defaults to `edopro-hd-downloader/`. Test legacy config upgrades against a copy first and verify provider order, local paths, and effective Yugipedia access in the installed app. Keep images under EDOPro's top-level `pics/`, including Field Spell crops in `pics/field/`.
- Support bare commands in both interactive and executable argument modes. Use `deck` for deck names or relative and absolute paths. Preserve aliases and chaining. Keep command help, preview behavior, and usage docs in sync.
- `all` runs bulk images, prerelease artwork, then `alt`. Keep each standalone command and the bulk-only variants usable. Respect source preferences and Yugipedia opt-in. Maintain readable verbose progress, compact silent progress, elapsed timings, and optional session logs.
- Keep `clear` scoped to downloader state. `purge` handles obsolete prerelease files. `purgeheavy` can also remove verified stock EDOPro art. Preserve custom artwork and explicit printing choices. Use hashes and existing provenance to avoid unnecessary downloads.

## Artwork

- Use local CDBs and the catalogue to resolve prerelease and alternate IDs. Require evidence before assigning a scan to an incremented ID. Keep anime, video game, TBR, Rush Duel, and tournament placeholders out of normal card processing.
- Treat card backs and missing files as unavailable. Report filenames, card names, IDs, and available source links. Keep cache and filesystem changes consistent under retries or interruption.
- Default image priority is YGOPRODeck, configured local sources, verified Yugipedia scans, then general Yugipedia discovery. Keep the provider flags independent in `[artwork_sources]`, with local paths under `local_artwork_source_paths`. Preserve rate limits, batch lookups, and caching. Keep card-data throttling separate from concurrent image transfers. Prefer usable Japanese art to no image when a better candidate is unavailable.
- Use verified historical printings for GOAT and pre-errata artwork. Prefer the appropriate English printing, use the historical cutoff, and favor Common or Rare when available. Preserve exact artwork identity and keep EXIF out of generated Field Spell crops.
