# Installing with Homebrew

[Homebrew](https://brew.sh) installs an app from a small file called a cask. `bloodseal cask` writes it for the `.dmg` you just made.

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

## If the downloads are somewhere else

Without a GitHub `homepage`, say where the `.dmg` files are:

```toml
homepage = "https://example.com/lamp"
downloads = "https://example.com/files/{version}"
```

bloodseal adds the name of the `.dmg` to that address. `{version}` stands for the app's version, and you can leave it out.

## From a workflow

The [GitHub Action](github.md) writes the cask when you ask for it:

```yaml
      - id: seal
        uses: HarjjotSinghh/bloodseal@v0.16.0
        with:
          cask: true
```

`steps.seal.outputs.cask` is the path of the file. Add it to the release next to the `.dmg`, then copy it to your tap.

## Apps Apple hasn't checked

Homebrew's own collection only takes apps that Apple has notarized. Your own tap takes any app. If the `.dmg` isn't notarized, the cask tells people how to open the app the first time.
