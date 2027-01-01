# Bundled FFF MCP server

These are unmodified binaries from [FFF v0.12.1](https://github.com/dmtrKovalenko/fff/releases/tag/v0.12.1).
The [upstream source](https://github.com/dmtrKovalenko/fff/tree/v0.12.1) is licensed
under the included MIT [LICENSE](LICENSE). `SHA256SUMS` contains the release asset
digests. Upstream's `install-mcp.sh` pins the same six from
[commit 31eee1e8](https://github.com/dmtrKovalenko/fff/commit/31eee1e8), made just after
the release; the script at the `v0.12.1` tag still pins v0.12.0.

The six targets cover macOS, Linux and Windows on x64 and ARM64. Linux uses the
static musl builds. The Core launcher selects and checks the appropriate file;
it never downloads or installs FFF. Native plugin updates distribute version changes.

To update, first read what changed in the program between the two releases: a digest
shows that a file is the published one, never that the release is good. Name in the pull
request a new install script, a new outside address, code that unpacks and runs itself and
another publisher, or that there is none of them. Then replace all six binaries from one
official release, refresh `SHA256SUMS` and this version record, and preserve the release's
license. `tests/test_fff.py` holds each file to the list, and the job `pins` of the
workflow *Weekly*, which starts in that pull request and every week, holds the list to the
digests that the release publishes: merge only when it is green. Keep POSIX binaries
executable and the binary Git attributes intact. Run the launcher/payload tests and a
native-host MCP smoke check before updating the plugin version. A checksum proves byte
identity, not execution compatibility on a platform that was not tested.
