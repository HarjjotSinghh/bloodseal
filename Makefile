BLOOD ?= $(if $(wildcard .tools/blood),$(CURDIR)/.tools/blood,blood)
# The same from another folder: a path in full, or a name to find on PATH.
BLOOD_PATH = $(if $(filter /%,$(firstword $(BLOOD))),$(BLOOD),$(if $(findstring /,$(BLOOD)),$(CURDIR)/$(BLOOD),$(BLOOD)))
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
	scripts/check-version.sh
	"$(BLOOD)" lint
	"$(BLOOD)" test
	cd updates && "$(BLOOD_PATH)" check && "$(BLOOD_PATH)" lint && "$(BLOOD_PATH)" test
	cd login && "$(BLOOD_PATH)" check && "$(BLOOD_PATH)" lint && "$(BLOOD_PATH)" test

e2e: build
	BLOOD="$(BLOOD)" python3 tests/e2e.py $(BIN)

# Packages the example app the way a user would. Needs the ui package, about 80 MB of downloads.
example: build
	BLOOD="$(BLOOD)" $(BIN) dmg example
	BLOOD="$(BLOOD)" $(BIN) doctor example

# The two files a release carries, in dist. bloodseal is a command-line tool, so it packs itself.
package: build
	BLOOD="$(BLOOD)" $(BIN) tar --binary $(BIN)

clean:
	rm -rf out dist example/dist
