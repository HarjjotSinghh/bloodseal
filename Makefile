BLOOD ?= $(if $(wildcard .tools/blood),$(CURDIR)/.tools/blood,blood)
BIN := out/bloodseal
# The oldest macOS the released program runs on.
export MACOSX_DEPLOYMENT_TARGET ?= 15.0

.PHONY: build test unit e2e example package clean
build:
	"$(BLOOD)" pkg fetch
	"$(BLOOD)" check
	mkdir -p out
	"$(BLOOD)" build --frozen bloodseal.main --release -o $(BIN)

test: build unit e2e

unit:
	"$(BLOOD)" lint
	"$(BLOOD)" test

e2e: build
	BLOOD="$(BLOOD)" python3 tests/e2e.py $(BIN)

# Packages the example app the way a user would. Needs the ui package, about 80 MB of downloads.
example: build
	cd example && "$(BLOOD)" pkg fetch
	BLOOD="$(BLOOD)" $(BIN) dmg example
	BLOOD="$(BLOOD)" $(BIN) doctor example

# The two files a release carries.
package: build
	tar -czf out/bloodseal-macos-arm64.tar.gz -C out bloodseal
	cd out && shasum -a 256 bloodseal-macos-arm64.tar.gz > bloodseal-macos-arm64.tar.gz.sha256

clean:
	rm -rf out example/dist
