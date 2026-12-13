# A pinned ESP32 build

The firmware build runs inside Docker: arduino-cli 1.6.0, ESP32 core 3.2.1, esptool 5.2.0 and nine pinned libraries. `versions.yml`, `libraries.txt` and `requirements.lock` are the version records. SCServo is distributed beside the sketch.

From `firmware/ugv02`, run `toolchain/setup.sh` with Docker available and Python 3.10 or later. Setup creates its own Python environment, builds or reuses the toolchain image, checks its versions, compiles the distributed sketch twice and compares binary hashes. The first setup needs network access to the pinned dependency archives.

```sh
toolchain/fw selfcheck
toolchain/fw build firmware/ROS_Driver toolchain/.out/release
toolchain/fw esptool --help
```

`SOURCE_DATE_EPOCH` controls compiler date macros. The build also writes the source identity into line 1011; a `+` marks an uncommitted sketch. `SHA256SUMS` accompanies the output binaries. The public export changes folder layout and a comment label, so compare builds within this public source tree rather than expecting its binary hash to equal a historical private build.

Compiler, core and libraries are pinned; base operating-system utility packages follow the selected Debian image's package repository. Cross-architecture binary equality has not been established. Large image archives, installed environments and build outputs are not distributed in Git.

On macOS, Docker cannot directly use a USB serial device. Use a host esptool environment at the pinned version or a deliberately configured serial bridge. No network bridge, port or device address is preconfigured here. Keep flash backups private; see the parent [firmware guide](../README.md) and [test plan](../../../docs/engineering/BJ-FTP-001/BJ-FTP-001_Firmware_Test_Plan.md).
