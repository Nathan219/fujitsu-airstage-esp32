# Bill of materials: AIRSTAGE-ESP32 dongle v0.4

Quantities for **one board**, and for **5 boards** with a few spares of the cheap parts. The links are DigiKey searches by part number. Check that each result is the exact part (package, voltage) before adding it to your cart. Mouser carries nearly all of these under the same part numbers.

| Ref | Qty / board | Qty for 5 | Part | Part number | Note |
|---|---|---|---|---|---|
| j_port | 1 | 7 | USB-A receptacle, horizontal, through-hole, 6.9 mm body (about 7.6 mm at the lip) | [61400416021](https://www.digikey.com/en/products/result?keywords=61400416021) | Würth WR-COM; trim the four pins and two shell pegs to 0.5 mm or less after soldering |
| mcu | 1 | 5 | Seeed XIAO ESP32-C6 | [XIAO ESP32C6](https://www.digikey.com/en/products/result?keywords=XIAO+ESP32C6) | Seeed Studio; soldered flat |
| u_buck | 1 | 5 | Buck regulator 5 V fixed, 2 A, TSOT-23-6 | [AP63205WU-7](https://www.digikey.com/en/products/result?keywords=AP63205WU-7) | Diodes Inc |
| l_buck | 1 | 5 | Inductor 6.8 µH, 4 × 4 × 1.8 mm | [SRN4018-6R8M](https://www.digikey.com/en/products/result?keywords=SRN4018-6R8M) | Bourns |
| c_out1, c_out2, c_5v_xiao | 3 | 17 | Cap 22 µF 25 V X5R 0805 | [CL21A226MAQNNNE](https://www.digikey.com/en/products/result?keywords=CL21A226MAQNNNE) | Samsung |
| c_12v_bulk | 1 | 7 | Cap 10 µF 25 V X5R 0805 | [CL21A106KAYNNNE](https://www.digikey.com/en/products/result?keywords=CL21A106KAYNNNE) | Samsung |
| c_12v_hf, c_bst | 2 | 12 | Cap 100 nF 50 V X7R 0603 | [CL10B104KB8NNNC](https://www.digikey.com/en/products/result?keywords=CL10B104KB8NNNC) | Samsung |
| q_rx, q_tx | 2 | 12 | N-MOSFET BSS138, SOT-23 | [BSS138](https://www.digikey.com/en/products/result?keywords=BSS138) | onsemi or any |
| r_rx_lv, r_rx_hv, r_tx_lv, r_tx_hv | 4 | 24 | Resistor 10 kΩ 1% 0603 | [RC0603FR-0710KL](https://www.digikey.com/en/products/result?keywords=RC0603FR-0710KL) | Yageo |
| r_sda, r_scl | 2 | 12 | Resistor 4.7 kΩ 1% 0603 | [RC0603FR-074K7L](https://www.digikey.com/en/products/result?keywords=RC0603FR-074K7L) | Yageo |
| r_led | 1 | 7 | Resistor 1 kΩ 1% 0603 | [RC0603FR-071KL](https://www.digikey.com/en/products/result?keywords=RC0603FR-071KL) | Yageo |
| d_rev, d_5v | 2 | 12 | Schottky 40 V 1 A, SMA | [SS14](https://www.digikey.com/en/products/result?keywords=SS14) | any SMA (DO-214AC) SS14 |
| tvs_in | 1 | 7 | TVS 18 V unidirectional, SMA | [SMAJ18A](https://www.digikey.com/en/products/result?keywords=SMAJ18A) | Littelfuse or any |
| f_in | 1 | 7 | PTC resettable fuse 0.5 A hold, 1.0 A trip, **24 V**, 1206 | [MF-NSMF050/24X-2](https://www.digikey.com/en/products/result?keywords=MF-NSMF050%2F24X-2) | Bourns; the plain MF-NSMF050 is only rated 13.2 V |
| led | 1 | 7 | LED green 0603 | [LED green 0603](https://www.digikey.com/en/products/result?keywords=LED+green+0603) | any; cathode mark matters |

Not fitted: `j_i2c` is four bare pads for an optional I²C sensor (3V3, GND, SDA, SCL). Solder its wires directly.

Bare PCB: order the Gerber zip from `hardware/fab/` from any fab (PCBWay, JLCPCB, …): 2 layers, **0.8 mm thick**, HASL or ENIG.
