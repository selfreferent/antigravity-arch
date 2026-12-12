# Google Antigravity for Artix and Arch

Unofficial x86-64 packaging for Google's standalone Antigravity desktop app.
Build the package locally from the versioned Linux download. The recipe verifies
its SHA-256 and preserves Google's application binaries and bundled notices.
[Google Antigravity downloads](https://antigravity.google/download?platform=linux)

## Install

### Option 1: Pacman repository (`sudo pacman -Syu`)

Add the GitHub Releases repository to `/etc/pacman.conf`:

```ini
[antigravity-arch]
SigLevel = Optional TrustAll
Server = https://github.com/selfreferent/antigravity-arch/releases/download/pacman-repo
```

Then sync and install:

```sh
sudo pacman -Syu antigravity-official-bin
```

### Option 2: Build locally with `makepkg`

Install `base-devel`, `git`, and `python` with your system package manager.
Build as a regular user.

```sh
git clone git@github.com:selfreferent/antigravity-arch.git
cd antigravity-arch
makepkg -s
sudo pacman -U "$(makepkg --packagelist)"
```

Launch **Antigravity** from the application menu or run `antigravity`.
The launcher uses Chromium’s unprivileged user-namespace sandbox.
If you use native Wayland or XWayland, you can explicitly select the backend after
quitting the app.

```sh
antigravity --ozone-platform=wayland
antigravity --ozone-platform=x11
```

The desktop entry handles browser callbacks through the `antigravity:` scheme.
If the browser launches a different app for that scheme, inspect the current
association with `xdg-mime query default x-scheme-handler/antigravity`. Choose
Antigravity in your desktop's application association settings.

## Update and remove

Check for a release with `scripts/check-upstream.sh`. An exit status of `0`
means current, `10` means a candidate is available, and `1` means the check failed.
After an update is merged, pull with `git pull --ff-only`, rebuild with `makepkg -sf`,
quit the app, then install with `sudo pacman -U "$(makepkg --packagelist)"`.
Keep the previous package file for rollback.

Remove the package with `sudo pacman -R antigravity-official-bin`. To roll back,
quit the app and install the retained package with `sudo pacman -U /path/to/previous.pkg.tar.zst`.
Pacman leaves home directory profiles and workspaces in place.

The repository-owned packaging code is [0BSD](LICENSE). Google supplies the
application and its third-party notices under their respective terms.
[Google Antigravity terms](https://antigravity.google/terms)
