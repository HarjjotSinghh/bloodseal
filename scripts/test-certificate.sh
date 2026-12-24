#!/bin/sh
# Makes a throwaway certificate for signing code, in a pretend home folder with its own keychain.
# Your own keychains are not touched: only programs started with HOME=FOLDER see the certificate.
# usage: scripts/test-certificate.sh FOLDER NAME [DAYS]
set -eu
[ -n "${1:-}" ] && [ -n "${2:-}" ] || { echo "usage: $0 FOLDER NAME [DAYS]" >&2; exit 2; }
mkdir -p "$1"
folder="$(cd "$1" && pwd -P)"
# In a real home folder this would replace the list of keychains that every app looks in.
if [ "$folder" = "$(cd ~ && pwd -P)" ] || [ -e "$folder/Library/Keychains/login.keychain-db" ]; then
    echo "$folder is a real home folder; name an empty one" >&2
    exit 1
fi
mkdir -p "$folder/Library/Preferences"
HOME="$folder"
export HOME
name="$2"
keychain="$HOME/test.keychain-db"
cat > "$HOME/certificate.cnf" <<END
[req]
distinguished_name = who
x509_extensions = signs_code
prompt = no
utf8 = yes
string_mask = utf8only
[who]
CN = $name
[signs_code]
basicConstraints = critical, CA:false
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, codeSigning
END
/usr/bin/openssl req -x509 -newkey rsa:2048 -nodes -days "${3:-2}" -config "$HOME/certificate.cnf" -keyout "$HOME/key.pem" -out "$HOME/certificate.pem" 2>/dev/null
/usr/bin/openssl pkcs12 -export -inkey "$HOME/key.pem" -in "$HOME/certificate.pem" -out "$HOME/certificate.p12" -passout pass:test
[ -f "$keychain" ] || security create-keychain -p test "$keychain"
security set-keychain-settings "$keychain"
security unlock-keychain -p test "$keychain"
security import "$HOME/certificate.p12" -k "$keychain" -P test -T /usr/bin/codesign >/dev/null
security set-key-partition-list -S apple-tool:,apple: -s -k test "$keychain" >/dev/null
security list-keychains -s "$keychain"
