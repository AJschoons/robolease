# RoboLease

RoboLease is meant to lease iOS simulators and other devices to coding agents, so that several
agents on one machine do not drive the same device at once. It is not released yet. Android emulators
come from pool rows of kind `android-emulator`, each naming an AVD with its `console_port` and
`adb_server_port`. `acquire` and `run` lease one with `--kind android-emulator` and start its
emulator, which is stopped when the lease ends; the lease carries its `serial` and
`adb_server_port`, `run` sets `ANDROID_SERIAL` and `ANDROID_ADB_SERVER_PORT`, and the device is
reached only as `adb -P <adb_server_port> -s <serial>`, never with `adb kill-server`,
`adb shell reboot -p` or another serial. Exit 6 means the emulator did not start; a sandboxed shell
cannot start one, so after exit 6 there an agent asks a person to run the command outside the
sandbox and does not retry it inside.
