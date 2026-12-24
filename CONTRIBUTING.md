# Contributing to bloodseal

bloodseal is a volunteer project with one maintainer, and no further release is planned at the moment. Fixes and questions are still welcome.

Search the [issues](https://github.com/HarjjotSinghh/bloodseal/issues) first. For a new command or setting, open an issue with the app you are trying to package before writing code. Everyone here follows the [code of conduct](CODE_OF_CONDUCT.md). For a possible vulnerability, use the [security policy](SECURITY.md) and not an issue.

## Build and test

You need an Apple silicon Mac, Xcode Command Line Tools, Python 3 and [Blood 0.0.22](https://github.com/anomalyco/blood/releases/tag/v0.0.22). Put `blood` on your PATH, or run `scripts/install-blood.sh .tools` to download the pinned version into `.tools/`.

```sh
make test      # check, lint, unit tests, end-to-end tests
make example   # package the example app; downloads the ui package
```

Unit tests sit beside the code in `src/*_tests.blood`. The packages in `updates/` and `login/` have their own, which `make unit` runs too; people compile them into their apps, so they share no code with `src/`. `tests/e2e.py` runs the built program on throwaway apps in a temporary folder. Add a case there for anything that touches files, signatures or disk images. The signing tests make their own certificate in a pretend home folder and leave your keychains alone.

A daily job runs all of this with the newest Blood. To move the repository to a new release, run `scripts/use-blood.sh VERSION`, then change it in README.md and this file.

## Rules for changes

- Every error says what is wrong and how to fix it.
- Never delete or replace a file bloodseal didn't make.
- No network requests unless the person runs a command that says it makes one.
- The README and the pages in `docs/` describe the newest release. Until the next one, describe a new flag or setting in `docs/unreleased.md` and `CHANGELOG.md`.

## Releases

Set the version in `package.blood`, run `scripts/check-version.sh` to see where else it goes, add a section to `CHANGELOG.md` and change its line about the newest release. Move what `docs/unreleased.md` describes into the README and the guides, then push a `v` tag. `.github/workflows/release.yml` checks that they agree, runs every test and publishes the files.

By contributing you agree to release your work under the [MIT license](LICENSE).
