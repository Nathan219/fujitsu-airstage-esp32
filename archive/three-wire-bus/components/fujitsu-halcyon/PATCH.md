Vendored from https://github.com/Omniflux/esphome-fujitsu-halcyon at commit
77dcea90be050ae5eb7607772669c789d034a5ce (MIT, see LICENSE.upstream).

Local change (esphome-fujitsu-halcyon.cpp, setup()): on ESP32-C6 (and other
newer targets) the RS485 config register is `UART_RS485_CONF_SYNC_REG` and
must be latched with `uart_ll_update()`. Upstream only uses
`UART_RS485_CONF_REG`, so it fails to compile on the C6. The patch is
#if-guarded and leaves the code unchanged on ESP32/C3/S3. Worth sending upstream.
