# Third-party notices

bloodseal's own code is available under the [MIT license](LICENSE).

- The released program is compiled with [Blood 0.0.22](https://github.com/anomalyco/blood/tree/0d07ddcf89721ce27cff19f8a346029fc0f28937) and contains parts of its standard library and its `toml` package, both pinned in [package.lock](package.lock). Copyright (c) 2026 Anomaly, under the MIT license below. Blood lists the works it builds on in its [own notices](https://github.com/anomalyco/blood/blob/0d07ddcf89721ce27cff19f8a346029fc0f28937/THIRD-PARTY-NOTICES.md).
- The [example app](example) also uses Blood's `ui` packages, from the same repository and under the same license.
- bloodseal runs tools that come with macOS and the Xcode Command Line Tools, such as `codesign` and `hdiutil`. Apple provides those separately, under its own terms.

An app you package keeps its own licenses. bloodseal adds none of its code to the app, apart from the short start script that the [`command`](docs/config.md#terminal-command) setting asks for. Check what the libraries and packages in your app ask of you.

## Blood

```
MIT License

Copyright (c) 2026 Anomaly

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
