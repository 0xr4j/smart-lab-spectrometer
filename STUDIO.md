# Smart Lab Spectrometer

The read-only preview at http://127.0.0.1:8001/experiment serves saved data. The updated hardware dashboard is at http://127.0.0.1:8000/experiment. After the instrument is idle and the original server has released the port, run **run_server.bat** from this directory to start the updated hardware dashboard. Use a single worker. Do not run capture scripts alongside the dashboard.

## Synchronization
See the [TIME1 guide](CONTROLLER.md) for sensor selection, stability checks and interpretation of timing errors. The dashboard includes an optional sensor trace. It uses software timing and requires the updated controller for board timestamps.

## Measurement

### Recording and comparing spectra

1. Choose an experiment, **Spectrum recording** and the optical geometry. Keep all runs in the same experiment with matching settings.
2. Set the scan range in nm or motor steps. The selected wavelength scale determines the motor bounds. Check the rounded spacing and exclusive upper bound. The output grid samples whole motor steps. Raw export keeps every acquired position.
3. If needed, enable manual calibration before the run and enter two known step and wavelength pairs. The fit is saved with that run. Choose **Reuse displayed scan settings** to repeat the fit for the next role. The calculator shows λ = A₀ + A₁ × step in nm and the inverse conversion without sending any motor command.
4. Record a blank with the light blocked if subtracting dark counts. Record a transmission reference or a reflection standard under the same conditions, then the sample. A luminescence background can be compared as a trace. It is only a valid denominator if it represents the appropriate optical reference.
5. Under **Run comparison**, select the matching runs and check detector counts for clipping. With dark correction enabled, the ratio is (sample − dark) / (reference − dark). Transmission is 100 × ratio and absorbance is −log₁₀(ratio). Reflectance uses ratio × standard reflectance in percent and assumes a constant standard across the range. Use counts for emission. Kinetics use the mean of the comparison runs.
6. Export the plotted CSV for processed values and retain raw data for reanalysis. The selected calibration also determines kinetic positioning in Studio.

### Acquisition details

- Choose PL, EL, TL, CL or D₂. These choices provide method metadata and condition prompts. TL selects kinetics by default. They do not operate a beam, bias supply, heater or lamp.
- A spectrum runs from end minus one down to start. Fast records one sweep. Slow records two at the same motor speed. Timing uses about 120 s positioning and 93 ms per position per pass from saved data. Stop skips future passes and waits for the current hardware transaction. It does not shut down sources or change EHT.
- In a spectrum CSV, raw is the detector count for that pass. The first pass y is its own count. Second pass y averages both readings at the same step. Filter pass_no to 2 for the final mean of a completed Slow scan. Check both passes for drift and clipping. No alignment or subtraction is imposed.
- Kinetics use the selected fit and convert the result to the controller scale. Choose a channel explicitly and verify its response for your setup. RDABS returns multiple channels and the requested interval is a lower bound. The plot uses actual response times. JSON retains detector replies. The current software EHT ceiling of 600 V is a restriction on inputs, not a detector rating. The 600 V recording clipped at 2,788 positions.
- A failed acquisition requires checking that the instrument is idle, then disconnecting and reconnecting before attempting a new run. A serial connection alone does not establish motor position.

## Fixed wavelength kinetics

Enter the desired wavelength in nm. Studio computes the nearest whole step from (target - intercept - axis offset) / slope and displays the requested step and estimated wavelength. At 500 nm the provisional reference gives step 5366, sent directly as <GOTOST,5366> using the vendor GotoStep command. READY cannot verify the mechanical or optical position. Verify with known lines before treating these values as absolute.

**Lock wavelength** sends SEEK0 first. After BUSY, SPECZERO and READY, it sends GOTOST with the calibrated step. A failed home prevents the target command. Neither command sets the motor direction bit. Locking does not start acquisition. **Preview** uses that recent position. **Start acquisition** positions automatically unless a matching lock less than 120 seconds old is available. Saved target_lambda retains the requested optical wavelength. In Studio kinetics, zero_offset_nm records the legacy transport offset (step / 10 minus target) used to reconstruct the integer step. Do not add this correction again.

For spectra and kinetics, choose **Manual calibration** and enter two step and wavelength pairs, or choose a saved lamp fit. Select **Use this fit for future runs** to persist the two points and axis offset in the current browser profile at this site. **Restore BaSO₄ default** resets that choice. Other browsers and Classic do not share the preference.

## Wavelength evidence

The dashboard defaults to the D₂ on BaSO₄ file (240–800 nm only). Its two provisional matches are 5192.519 → 482.180 nm and 6858.305 → 652.952 nm. At the unused third feature the predicted wavelength is 1.396 nm high. Historical scales remain available with archived runs.

### Recalibrate with a lamp

Open **Recalibrate with a lamp** in spectrum mode. Use a completed single sweep or choose **Prepare calibration run**. This prepares a separate experiment with raw step bounds. Review the range, source, and EHT before starting acquisition. Enter two known wavelengths in ascending order. **Fill D₂ on BaSO₄ lines** uses the file's peaks, which are specific to that reference. For a different lamp, use its known lines. Enter approximate motor steps if the peaks have shifted.

**Find peaks & calculate** searches both windows for unsaturated peaks and computes background-subtracted centroids. Inspect their identities before selecting **Save & use lamp fit**. The fit applies to scans in this tab. On reload the browser default is restored. Select **Saved lamp** to reuse the browser-local fit. A third known line and a repeat scan are independent checks. Two anchors alone cannot establish accuracy or repeatability.

The nominal 10 steps/nm scale is a working assumption. The provisional D₂ scale assigns steps 5192.519 and 6858.305 to 486.0 and 656.1 nm. The separate BaSO₄ scale matches two features in the supplied 240–800 nm reference. A third feature misses by +1.396 nm on that scale. This error does not quantify D₂ accuracy. Both mappings extrapolate outside the two anchor steps. Neither writes controller memory. Studio sends calibrated kinetic positions directly as integer GOTOST commands.

Run export_provisional.py to regenerate the full wide scan with both candidate axes. Keep the d2_checks directory with the app. Before permanent calibration, confirm repeatable unsaturated peaks on independent sweeps, resolve the shifted short scan, and verify against independent known lines across the working range and the instrument's calibration procedure. No permanent write is implemented.

## External Uno and Nano controller

See [the SL2 controller guide](CONTROLLER.md) for the new firmware, compatible devices and commissioning.

## Legacy SL1 simulator

Use a second serial port. COM12 is reserved. SmartLabBench/SmartLabBench.ino simulates all channels without using output pins. It responds to ID? with SL1 BENCH. Connect sends OFF after identity verification. Arm and Request are explicit actions. Values from BENCH are simulated, including telemetry attached to physical spectrometer data. Missing or stale snapshots are left blank. Closing the browser stops polling.

An actual controller needs separately validated firmware, equipment-specific independent interlocks, timeout handling and reviewed limits. No equipment-specific driver is bundled. The server reads an optional local JSON file named by SMARTLAB_CONTROLLER at startup. It requires identity matching LAB_[A-Z0-9_]+ (up to 30 suffix characters), watchdog_and_interlocks_verified set to true, and limits mapping each enabled key to an approved [minimum, maximum] pair. No live profile is supplied. The declaration does not verify hardware. Serial identity is a compatibility check only.

SL1 uses 115200 baud and newline-terminated ASCII. ID? returns SL1 followed by the identity. OFF, ARM, READ and SET key value return STATE followed by armed (0 or 1), light_pct, temperature_C and field_V_cm in that order. Polling normally occurs every 800 ms. The bench watchdog disarms after 2500 ms of silence. An actual controller must enforce its own limits and fail-safe behavior independently of the PC. No beam-enable command exists.

## Offline checks

Run with the project virtual environment. Backend tests use httpx. Browser tests use Playwright with installed Chrome. test_preview.py requires a read-only preview launched with SMARTLAB_OFFLINE=1 on port 8001. test_live_ui.py uses a temporary server, fake serial I/O and temporary files. test_studio.py replays recorded replies and tests the API. test_kinetic_offline.py requires Node.js. test_bench.cpp runs a host simulation using g++ and is not a board build.
