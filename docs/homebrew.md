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

For each new version, make the `.dmg` and the cask again and replace the file in `Casks`.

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

The [GitHub Action](github.md) writes the cask when you ask for it:

```yaml
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.18.0
        with:
          cask: true
```

`steps.seal.outputs.cask` is the path of the file. Add it to the release next to the `.dmg`, then copy it to your tap. A tool needs no setting for this: when `tar` writes a formula, `steps.seal.outputs.formula` is its path.

## Apps Apple hasn't checked

Homebrew's own collection only takes apps that Apple has notarized. Your own tap takes any app. If the `.dmg` isn't notarized, the cask tells people how to open the app the first time.
