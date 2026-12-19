# Maintaining the package

Run `scripts/validate.sh` with makepkg, Python, Git, and desktop-file-utils
available. `scripts/validate.sh --full` also needs the recipe dependencies,
namcap, zstd, and access to Google's download. CI installs the built package in
clean Artix and Arch containers and checks the installed dynamic links and
desktop metadata. Desktop startup and browser handoff are separate acceptance
checks.

`scripts/check-upstream.sh --json` discovers and inspects the current official
Linux x64 tarball. `scripts/update-upstream.sh --json` updates the recipe and
generates `.SRCINFO`. These commands require curl, readelf, and vercmp. A newer
version resets `pkgrel` to 1. A release with the same version and a changed build
ID or digest increments `pkgrel`. Review same-version replacements before
merging. The pinned SHA-256 identifies the bytes obtained directly from Google
over HTTPS.

The scheduled GitHub workflow validates both distros before opening or updating
the fixed `automation/antigravity-upstream` PR. Under **Settings → Actions →
General**, enable **Allow GitHub Actions to create and approve pull requests**.
Keep default workflow permissions read-only. The publisher requests write
permissions for its own job and never approves or merges the PR. The Actions
handoff contains only version, hash, and validation metadata.

Changes to vendor layout, callback integration, ELF dependencies, or reviewed
namcap findings require maintainer review. Inspect the downloaded archive and
derive dependencies from the actual ELF files and their Artix and Arch
providers. Record the exact reviewed exception and its rationale in
`tests/namcap-reviewed.json`. Refresh source checksums and regenerate
`.SRCINFO` with `makepkg --printsrcinfo > .SRCINFO` after changing a local
source. Keep the prior automation branch intact until validation passes.

On Artix, launch with a fresh profile or throwaway desktop user. Check menu
launch, Wayland, XWayland, and the browser handoff from the sign-in button.
Test the callback association using a fixture URL and omit OAuth codes or
account information from logs. Before a potentially incompatible upgrade,
back up your Antigravity configuration and retain the previous pacman package.
Review `git diff --check` before publishing.

## Publishing signed releases

The publication workflow builds once and tests that package in fresh Arch
and Artix containers. Only after both installs pass does the `pacman-signing`
environment use `PACMAN_SIGNING_SUBKEY` and `PACMAN_SIGNING_PASSPHRASE`.
Restrict that environment to the protected main branch. Keep the primary
secret key out of Actions.

If an upload fails, use **Re-run failed jobs** on that run within seven days.
The publish job reuses the signed artifact, checks the digests of any existing
package and signature, and uploads missing assets before replacing the databases.
During database replacement a client might see a signature mismatch. Retry
after publication finishes. If the artifact expires, the main branch advances,
or bytes conflict, prepare a new release with an increased `pkgrel` and
regenerate `.SRCINFO`. Retain previous packages for clients using older databases.

Before signing subkey expiry, issue a replacement under the same primary key.
Update the checked-in public certificate, workflow signer fingerprint and
environment secrets together. Have users import the updated certificate with
`sudo pacman-key --add keys/antigravity-repository-public.asc` before switching.
On suspected key compromise, suspend publication, revoke the affected key,
and distribute the revocation and replacement certificate independently.
A new primary key requires fresh fingerprint verification and local signing.
