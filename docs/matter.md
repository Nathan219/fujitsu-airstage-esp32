# Matter support

The firmware runs ESPHome and Matter **at the same time**. Home Assistant keeps the full ESPHome device (every sensor, switch and vane select), and the same heat pump can also be paired straight into Apple Home, Google Home, Alexa, SmartThings or Home Assistant's own Matter integration, with no bridge in between.

ESPHome 2026.11 has no Matter support of its own, so this comes from a local external component, `firmware/components/matter_climate`. It builds Espressif's `esp_matter` SDK (1.6.1, from the IDF component registry) into the ESPHome firmware and exposes the `climate` entity as a Matter endpoint.

## How it works

- **One Wi-Fi connection.** ESPHome joins Wi-Fi as usual. Once the device has an IPv6 address, Matter starts on the same connection. Matter only observes the Wi-Fi state ("application controlled" mode), so it never fights ESPHome over reconnects.
- **No Bluetooth.** The device is already on your network, so controllers commission it over Wi-Fi (on-network discovery). The Bluetooth stack isn't compiled in, which saves flash and RAM.
- **mDNS is shared.** ESPHome's mDNS and Matter's DNS-SD both listen on UDP 5353. The component switches ESPHome's mDNS to its socket backend so that both can bind the port.
- **Device type.** By default the heat pump is a Matter **Thermostat** with a **Fan Control** cluster, which every ecosystem supports. Set `device_type: room_air_conditioner` to expose it as a Room Air Conditioner (On/Off + Thermostat + Fan Control) instead, if your controller handles that type well.

| Matter | Heat pump |
|---|---|
| System mode Off / Auto / Heat / Cool / Fan only / Dry | Off / Auto / Heat / Cool / Fan / Dry |
| Heating and cooling setpoints | the single target temperature (both setpoints mirror it, in 0.5 °C steps from 16 to 30 °C) |
| Local temperature | indoor temperature |
| Outdoor temperature | outdoor temperature sensor |
| Running state / running mode | heating, cooling, drying or fan, as worked out by the `fujitsu_ac` component |
| Fan mode Auto, or speed 1–24 % / 25–49 % / 50–79 % / 80–100 % | Auto, Quiet / Low / Medium / High. Matter's Low, Medium and High buttons give 33, 66 and 100 %. Fan Off turns the unit off. |

Swing, vanes, Economy, Powerful and the special modes (coil dry, minimum heat…) stay ESPHome-only.

In Auto mode Matter controllers show a heat/cool range. The unit has only one target, so whichever end you move last becomes the target and both ends snap to it.

## Pairing

1. Flash the firmware and let it join Wi-Fi.
2. Get the setup code from either place:
   - the **Matter Pairing Code** sensor in Home Assistant (11 digits), or the **Matter QR Code** sensor (`MT:…`), or
   - the ESPHome log, which prints both codes plus a link that renders the QR code.
3. In your Matter app choose "add device", then "more options" / "enter code manually", and type the 11-digit code, or scan the QR code.

The pairing window is open for 15 minutes after each boot while the device has no pairings. Press **Open Matter Pairing Window** to reopen it. To add a second ecosystem later, use the "share device" / "pair with another app" option in the one you already paired with. Matter allows several controllers at once.

**Remove Matter Pairings** removes every Matter fabric (pairing) and restarts. ESPHome, Wi-Fi and Home Assistant are unaffected.

### The setup code

Each device makes its own random passcode, discriminator and SPAKE2+ salt on first boot and stores them in NVS, so they survive OTA updates. To fix them instead (for example to print a label), set them in YAML:

```yaml
matter_climate:
  climate_id: heat_pump
  passcode: 34971025      # 1..99999998, not 12345678, 87654321 or eight repeated digits
  discriminator: 1234     # 0..4095
```

### Test certificates

The firmware uses the Matter SDK's **test device attestation certificate** (vendor 0xFFF1, product 0x8000), as every hobby Matter device does. Each ecosystem treats that differently:

- **Apple Home:** shows "Uncertified Accessory"; tap **Add Anyway**.
- **Home Assistant (Matter integration):** works as is.
- **Google Home:** first create a Matter integration for vendor `0xFFF1`, product `0x8000` in the Google Home Developer Console with the same Google account. Without it Google refuses the device.
- **SmartThings:** enable developer mode in the app, or it may refuse test devices.
- **Alexa:** Amazon doesn't accept test-certificate devices. Use Alexa through Home Assistant, or pair Alexa via Matter sharing from another controller if your Echo supports it.

## Resource use

Built for the XIAO ESP32-C6 with ESPHome 2026.11.1, the firmware uses 1.61 MB of the 1.79 MB app slot (88 %) and 197 KB of static RAM out of 452 KB. ESPHome's two-slot OTA layout is unchanged, so OTA updates keep working. That leaves about 220 KB of flash headroom for adding more ESPHome components.

## Turning Matter off

Delete the `matter_climate:` block (and `network: enable_ipv6: true` if nothing else needs it) from `firmware/fujitsu-airstage.yaml`. The firmware is then plain ESPHome again. Matter's pairings stay in NVS and come back if you re-enable it.

## Alternative: Matter via Home Assistant

If you'd rather not run Matter on the device, Home Assistant can still re-export the ESPHome climate entity: install **Matterbridge** (with its Home Assistant plugin) or **Home Assistant Matter Hub**, expose only `climate.heat_pump`, and pair the bridge.

## Thread

The XIAO ESP32-C6 also has an 802.15.4 radio. This firmware uses Matter over **Wi-Fi**, because ESPHome's API needs Wi-Fi anyway and running both radios at once would cost Wi-Fi throughput for no gain.
