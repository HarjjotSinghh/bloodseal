# Installing with Homebrew

[Homebrew](https://brew.sh) installs an app from a small file called a cask. `bloodseal cask` writes it for the `.dmg` you just made. A program for the terminal has a formula instead: see [command-line tools](#command-line-tools).

1. Add these to `bloodseal.toml`, above the first line that has `[ ]` around a name:

   ```toml
   homepage = "https://github.com/you/lamp"
   about = "Switches a lamp on and off"
   ```

2. Run `bloodseal dmg`, then `bloodseal cask`. The second writes `dist/lamp.rb`.
3. Publish that exact `.dmg` as a GitHub release tagged with a `v` and the version, such as `v1.0.0`. The cask holds the checksum, so a `.dmg` you build again later won't match.
4. Make a public repository called `homebrew-tap`, and put `lamp.rb` in a folder called `Casks`.

People then install the app with:

```sh
brew install --cask you/tap/lamp
```

For each new version, make the `.dmg` and the cask again and replace the file in `Casks`. [GitHub can do that for you](#from-a-workflow).

## Command-line tools

For a [tool](config.md#command-line-tools), `bloodseal tar` writes the formula together with the archive, once the settings have a `homepage` and an `about`. An older formula in that folder goes away when they no longer do.

1. Run `bloodseal tar`. It makes `dist/count-macos-arm64.tar.gz` and `dist/count.rb`.
2. Publish that exact `.tar.gz` as a GitHub release tagged with a `v` and the version.
3. Put `count.rb` in a folder called `Formula` in your `homebrew-tap` repository.

People then install the tool with:

```sh
brew install you/tap/count
```

macOS doesn't block a tool that Homebrew installed, even when Apple hasn't checked it.

## If the downloads are somewhere else

Without a GitHub `homepage`, say where the `.dmg` or `.tar.gz` files are:

```toml
homepage = "https://example.com/lamp"
downloads = "https://example.com/files/{version}"
```

bloodseal adds the name of the file to that address. `{version}` stands for the app's version, and you can leave it out.

## From a workflow

A release on [GitHub](github.md) can put the new cask or formula into your tap by itself. In your app's folder, run:

```sh
bloodseal github --tap you/homebrew-tap
```

The workflow then ends with this step, after the one that makes the release:

```yaml
      - uses: HarjjotSinghh/bloodseal/tap@v0.32.0
        with:
          tap: you/homebrew-tap
          file: ${{ steps.seal.outputs.cask }}
          key: ${{ secrets.HOMEBREW_TAP_KEY }}
```

If you already have a `release.yml`, add the step at the end by hand, and `cask: true` to the settings of the first action. Give `${{ steps.seal.outputs.cask }}` to `gh release create` as well, so that the release has the file too. For a tool, the file is `${{ steps.seal.outputs.formula }}`, and it needs no `cask: true`.

### A key for the tap

The workflow of one repository can't write to another, so it needs a key. This one opens your tap and nothing else. The tap has to exist on GitHub, but it may be empty. In your app's repository, run:

```sh
ssh-keygen -t ed25519 -N "" -C "releases of lamp" -f tap-key
gh repo deploy-key add tap-key.pub --repo you/homebrew-tap --title "Releases of lamp" --allow-write
gh secret set HOMEBREW_TAP_KEY < tap-key
rm tap-key tap-key.pub
```

Every app needs a key of its own. To take one back, delete it under Settings, Deploy keys in your tap.

### What it does

- A cask goes into `Casks`, a formula into `Formula`. If your tap keeps its formulas in `HomebrewFormula` or at the top, it goes there. A file that is already in a subfolder is replaced where it is.
- If the tap already has a newer version, it stays. That goes for plain numbers such as `1.10.0`. A version such as `1.10.0-beta` is always replaced.
- If two releases update the tap at the same moment, the later one starts over with what is there now, up to five times in all.
- If the file or its folder in the tap is a link, the step stops and changes nothing.
- If the tap can't be updated, the release is still there, and it has the file. Put it into the tap by hand. Running the job again won't help, because the same release can't be made twice. Only a missing key shows before the release: then add the key and run the job again.

This was tested with git repositories on the same Mac, not yet with a real tap on GitHub.

## Apps Apple hasn't checked

Homebrew's own collection only takes apps that Apple has notarized. Your own tap takes any app. If the `.dmg` isn't notarized, the cask tells people how to open the app the first time.
