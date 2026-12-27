# Smart Lab external controller • SL2

Use the **Arduino Uno R3 or classic Nano with ATmega328P**, one board per session. The same sketch builds for either board. Other Uno or Nano processors require a port. COM12 belongs to the original spectrometer. Never upload this sketch to COM12.

## Synchronization • TIME1

Use this version of SmartLabControl.ino for a timed run. In Acquisition settings select Synchronize Arduino readings and choose one reference channel. Select the maximum allowed absolute time difference in milliseconds (default 750). A smaller window leaves more gaps. The signal plot uses all detector points. The linked sensor plot uses elapsed time since the first point and shows gaps where no sample was accepted.

- Software timestamps use the host monotonic clock, with a UTC origin stored per run. The detector timestamp is the arrival of its numeric serial line. The Arduino reports its millisecond counter and sensor read completion ticks. The host estimates report time from the midpoint of its serial round trip and subtracts sensor age. These are estimates. USB buffering, integration duration, conversion latency, asymmetric response time and oscillator drift affect alignment. No shared trigger or exposure clock is available.
- Independent read-only POLL requests during synchronized acquisition have a 120 ms pause between responses and the next query. Polls cannot extend the actuator watchdog. Actual conversions are slower and depend on active sensors. Repeated timestamps for the matched channel are counted once. A missing sensor stays blank. Legacy firmware uses host receipt time and cannot run a stability check.
- Previous uses the most recent qualifying reading. Nearest allows a later reading when saving the run. Live traces use previous matches. Wait for the saved run before exporting final data. Only the selected sensor determines the match. Other channel values come from the same reply and may have different completion times. A slow scan retains both raw passes in time order.
- The optional stability requirement checks measured values against a target, tolerance and hold time. Values outside tolerance or large gaps interrupt the hold. It does not set outputs. Kinetic positioning can occur before this check. A spectrum still requires positioning afterward. Check the saved trace to verify conditions during exposure. If telemetry fails during a sweep, the spectrometer finishes independently. Review missing matches before analysis.
- CSV fields include detector point_id, host_s, sync_channel, frame_id, sync_delta_ms (positive means later sensor), sample_s, sample_id (probe cycle), rtt_ms and sync_quality. An out-of-window delta is a rejected candidate. JSON also retains original frames, timing metadata and errors. Repeated frame IDs indicate reuse. The displayed timing gap is not a guaranteed accuracy.
- Check link sends only the spectrometer firmware query. It verifies a response without positioning, lamp control, voltage changes or data acquisition.

## Start with monitoring

1. Open SmartLabControl/SmartLabControl.ino in Arduino IDE with Config.h alongside. Install Arduino AVR Boards 1.8.8, Adafruit MAX31865 1.6.2, Adafruit MAX31856 1.2.8, SparkFun TMAG5273 2.0.0, SparkFun Toolkit 1.2.1 and Adafruit BusIO 1.17.4. The project also contains a private CLI under .venv/avr for test builds.
2. Check sensor wiring, module voltage compatibility and Config.h. Disable any absent sensor. The starting assumptions are a three-wire PT100 board with a 430 ohm reference and a K thermocouple. Confirm actual probe, jumper positions and reference resistance. For PT1000 set the actual nominal and reference values. The Hall probe is optional and disabled initially.
3. With all actuator connections isolated and de-energized, select the separate board and its own USB port. Select the actual Nano bootloader if applicable. Compile and upload the monitor build. Close Serial Monitor before connecting in Chrome. No live equipment profile is shipped.
4. At [the dashboard](http://127.0.0.1:8000/experiment) select the second USB port and **Connect Arduino**. The controller identifies itself and receives OFF. Missing channels show a dash. Select **Log external readings** before acquisition for time-associated snapshots in JSON and CSV. The sample age is seconds since the server received telemetry. Sensor conversions have additional latency. The display is not synchronized instrumentation.
5. Compare readings with traceable references at several temperatures before use. The requested −200 to 800 °C is a measurement goal. Probe construction, insulation, lead resistance, mounting and calibration determine usable range. Heater feedback uses only the selected sensor. The code provides heating with hysteresis, no refrigeration, cryostat control, automatic temperature ramp or PID. Independent overtemperature protection is required. A probe fault may look plausible if a bus or module fails.

## Logic connections

| Uno / Nano | Connection | Reference interface |
|---|---|---|
| D0 / D1 | USB serial to Smart Lab | 115200 baud, newline frames. Reserve for the PC |
| D2 RX / D3 TX | One Keithley at a time | 9600 8N1, no echo, LF-terminated replies. See below |
| D4 | Hardware permit sense | Active low, open means inhibit. Sense a separate safety chain |
| D5 | Light command | PWM input of an isolated constant-current LED driver. No D₂ lamp ignition controls |
| D6 | Coil current command | PWM-compatible input to an external regulated unipolar current driver. Confirm scale and PWM acceptance |
| D7 | Common enable request | Active high. Provide external default-off gating for every connected actuator |
| D8 | Excitation home | Normally closed to logic ground until actuated. Separate end-stop protection required |
| D9 / D10 | MAX31865 / MAX31856 chip select | Independent SPI CS, idle high |
| D11 / D12 / D13 | SPI MOSI / MISO / SCK | Shared between compatible sensor modules |
| A0 | Heater SSR command | Active high through an appropriate isolated interface |
| A1 | Auxiliary supply SSR command | Binary enable only. Separate from heater |
| A2 / A3 | Excitation STEP / DIR | Driver with STEP/DIR inputs such as a DRV8825 carrier and a compatible bipolar stepper |
| A4 / A5 | SDA / SCL | Optional TMAG5273 over voltage-compatible I²C with level translation as required |

The table describes logic signals only. No pin sources load current. All outputs need external biasing to remain off at reset, during upload and on loss of controller supply. Do not connect RS-232 levels to logic pins. Do not connect a coil, mains load, motor or lamp directly to a pin.

### Hardware selection and limits

- For a resistive AC heater, evaluate an isolated zero-cross AC SSR. A DC supply/load needs a compatible DC switch. Check load type, inrush, off leakage, dissipation, heatsink, fusing and ratings. Assume a failed SSR can leave power on. Use an independent disconnect and thermal trip. See [Omron SSR guidance](https://www.ia.omron.com/support/faq/answer/18/faq02150/index.html).
- Light is a duty request. Match the driver to the source's exact current, voltage, thermal limits and modulation input. Do not use this output as a discharge-lamp power supply.
- For magnetic work use an appropriate coil, regulated driver with energy-recovery or inductive protection, independent coil thermal and current limits, and a calibrated Hall probe at the sample. The dashboard reports commanded current and measured Z field separately. It does not regulate B in closed loop. Verify probe axis, range, offset, saturation and sample geometry. See [TI TMAG5273](https://www.ti.com/product/TMAG5273).
- For the excitation stage, determine motor torque, gear ratio, current, driver cooling, microstepping, hard travel and limit operation from the actual unit. Home searches toward DIR low, then backs away until the switch releases. Starting with the switch open faults. The release edge defines step zero. Confirm the direction and measure travel, release budget, homeNm and nmPerStep. Use independent spectral references. The linear approximation assumes increasing wavelength and ignores backlash. No encoder, acceleration ramp or motion verification is present. Step intervals can stretch during sensor reads. Use only with a suitably slow validated mechanism. OFF invalidates position. See [DRV8825 carrier](https://www.pololu.com/product/2133).
- [MAX31865 reference selection](https://learn.adafruit.com/adafruit-max31865-rtd-pt100-or-pt1000-amplifier/f-a-q) and [MAX31856 sensor specifications](https://www.analog.com/en/products/max31856.html) describe sensor-specific limitations.

### Keithley signal path

Choose cfg::model at compile time. **2400** uses an isolated TTL-to-RS-232 interface. **2450** uses a transparent isolated UART-to-Ethernet gateway configured as a TCP client of the instrument's LAN raw socket on port 5025. Use native SCPI on the 2450. These drivers do not implement USB host or GPIB. Check the device identity string, line endings and query timing before commissioning. The firmware expects a reply within 350 ms and rejects malformed data. Arming an enabled SMU sends a reset and changes measurement settings. Use a dedicated device. Never rely on serial OFF to remove voltage after communication loss. The separate safety chain must remove access to hazardous energy even if SCPI fails.

Verify voltage and current compliance with a suitable dummy load and independent measurement. The electric-field request uses V = E × gap in cm for an approximately uniform parallel-plate arrangement. Readback uses measured terminal voltage divided by gap. This is an estimate of sample field. A zero voltage request sends output off. The 2400 and 2450 SCPI branches have been compiled and tested with mock replies only. See [2400 manual](https://download.tek.com/manual/2400S-900-01_K-Sep2011_User.pdf) and [2450 reference](https://download.tek.com/manual/2450-901-01_D_May_2015_Ref.pdf).

## Commissioning

Only enable channels with validated hardware and independent safeguards. No universal laboratory voltage, lamp current, heater capacity, electrode gap, motor travel or coil limit follows from these model names. Record the actual ratings and reviewed working limits. Populate the corresponding Config.h constants, including session duration. Channels are compiled out by default. The working limits must fit the hardware, sensor and specimen. The firmware checks upper limits independently. Do not use the synthetic test fixture as an equipment profile.

The process environment variable SMARTLAB_CONTROLLER points to a local JSON file. Use controller.template.json as a **disabled worksheet**. Delete unneeded keys and replace each null bound with its verified numerical value. Enable the verification flag only after testing independent protection. Set identity to LAB_AVR. The app exposes the intersection of firmware capabilities and server profile keys. Rebuild firmware after changing its constants and restart the backend after changing its profile. Keep the profile private and local. No profile is needed for monitoring.

Confirm each setpoint in the UI. The board watchdog and 2.5-second communication timeout reduce risk but cannot guarantee physical shutdown. Slow PC polling, sleep or background tab throttling can cause disarm. Check physical output state after every fault. The OFF button addresses the external controller only. The spectrometer Stop control is separate. Commission with dummy loads first and test independent cutoff, stuck relay, stale serial data, sensor disconnection, blocked motion and power loss before any physical experiment.

### Verification files

From the SmartLabSpectrometer directory, use the project Python environment. test_control_build.py compiles monitor and synthetic all-channel builds for both boards and both SMUs. test_control_host.py runs C++ control logic with fake pins and serial replies. test_studio.py exercises backend and saved records. test_preview.py uses the offline server on 8001. test_live_ui.py uses an isolated temporary server and fake spectrometer. No test uploads firmware.
