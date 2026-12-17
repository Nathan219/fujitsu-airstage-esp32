# Archived: 3-wire (Red/White/Black) bus design

First version of this project, for AirStage-H units with the 3-wire wired-remote bus
(MCP2021A LIN transceiver + Omniflux/esphome-fujitsu-halcyon, patched for ESP32-C6).
The ASUH09KPAS units use the Wi-Fi dongle UART port instead, so the active design moved to that.
To rebuild: copy main.ato into hardware/ and make_parts_3wire.py over tools/make_parts.py, then run it.
