# Smart Lab Spectrometer
## Instrument journal and engineering handover

**Mohd Vasim · Raj Jha**  |  **27 December 2026**  |  **MOTRAS · Windows x64 · Studio**

> **What we established.** The computer can command the monochromator, acquire raw detector data, plot spectra and kinetic traces, and save the measurement context. The last recorded 500 nm lock reached the controller's zero indication and received a target acknowledgement. We still need an independent spectral line to establish where the optics actually landed.

[Run the instrument](#1-start-here) · [Journal](#2-lab-journal) · [Lock investigation](#3-the-lock-investigation) · [Calibration](#4-wavelength-calibration) · [Resolution](#5-resolving-power-and-line-width) · [Measurements](#6-measurement-recipes) · [Electronics](#7-external-controller) · [Timing](#8-synchronization) · [Software](#9-software-map) · [Tests](#10-verification) · [Recovery](#11-fault-finding) · [Next session](#12-next-lab-session) · [Archive](#13-record-index)

### Reading this journal

| Mark | Meaning |
|---|---|
| **Recorded** | A saved file contains measurements or a controller reply. Follow the link to inspect it. |
| **Observed** | A person at the instrument reported movement, or the live session showed a reply. |
| **Calculated** | A result derived from the stated data and assumptions. |
| **Simulated** | A software test used synthetic values, recorded replies or substitute hardware. |
| **Open** | The available observations do not establish the claim. |

This is a dated snapshot. A port number, a saved lock, and a previous lamp or EHT setting cannot establish the current physical state. Times below use the local session clock. File names identify when an experiment container was created. Individual runs within it can be later.

## 1. Start here

### Purpose and physical layout

Smart Lab brings a motorized monochromator and a detector under one local interface. In a **spectrum**, wavelength changes and the detector records one value at each step. In **kinetics**, the monochromator holds one selected position while the detector is sampled over time. The same wavelength model connects the two measurements.

```text
Light source → sample / standard → detection monochromator → detector
                                          ↑                   │
                                     MOTRAS controller ←──────┘
                                          ↕ USB serial
                                Local Python service ↔ Studio
                                          ↕ separate USB serial
                          Optional Uno / Nano → external equipment
```

The optical drawing is schematic. In emission work, the excitation source and optional excitation monochromator form a separate path into the sample. The Arduino stage and the MOTRAS detection motor have different home references and different calibrations.

### Quick start on a Windows computer

1. Copy [SmartLab.exe](https://github.com/0xr4j/smart-lab-spectrometer/releases/download/v1.0.0/SmartLab.exe) into a writable folder. Bring `calibration.json` and `experiments_data/` from a previous portable installation if needed. Keep an archive copy before merging data.
2. Connect the spectrometer by USB. Windows must recognize its serial adapter. The associated COM number can change. This bench used **COM12 at 9600 baud**. The firmware check previously returned **2.50**.
3. Double-click the EXE and keep its console open. It starts a single local service and opens [Studio](http://127.0.0.1:8000/experiment). Python and the application dependencies are included. The browser and USB driver belong to Windows.
4. Select the correct port and choose **Connect**. **Check link** queries firmware. Neither operation demonstrates wavelength accuracy. An attached Arduino needs a second port.
5. Check the selected calibration, optical setup, sample identity, lamp, slit, detector channel, EHT and enclosure. Follow the equipment-specific approved procedure. Do not infer permitted settings from a previous experiment.
6. After the run, wait for completion and inspect the point count. Export raw data, the displayed plot and JSON. Finish the instrument shutdown procedure separately. When idle, disconnect and press **Ctrl+C** in the server console.

**One server at a time.** The EXE and [run_server.bat](run_server.bat) both use port 8000. Closing a browser tab leaves the server running. The local address belongs to the computer running the service. It does not give another PC remote control.

### What travels with the application

| Item | How it moves |
|---|---|
| Studio, Classic, serial runtime and saved reference examples | Bundled in the EXE |
| D₂ on BaSO₄ starting calibration | Bundled by default, always provisional |
| Preferred two-point fit, axis offset and saved lamp fit | In portable mode the app writes `calibration.json` next to the EXE. Copy it with the EXE. |
| A fit saved in the original website | Open the same browser profile and local address. Select **Use this fit for future runs** if necessary, then **Export calibration.json**. Place the file beside the closed EXE before opening it. |
| Prior experimental records | Copy the [experiments_data](archive/2026-12-27/experiments_data/) folder separately. Check for duplicate experiment IDs. |
| USB drivers, board firmware, verified controller profile and physical alignment | Check separately at the destination. Never treat another instrument as calibrated by copying this file. |

The original browser showed the BaSO₄ default at packaging time. The test calibration used to exercise transfer was synthetic and was kept out of the distribution. A one-run manual fit travels with the saved run. It becomes the startup preference only through the explicit save action.

## 2. Lab journal

### Entry 01 · Getting a serial reply

The starting problem was practical. A page could say “locked” while the monochromator made no sound. We separated three claims that had been conflated.

1. **Port open** means Windows granted a serial handle.
2. **Controller ready** means a command finished according to the protocol.
3. **Correct wavelength** needs independent optical evidence.

The project moved to a local service with PySerial and a browser dashboard. [SerialPortManager](motras_experiment_gui/serial_manager.py) owns the connection. A single worker and exclusive instrument operations keep two browser actions from driving the same port concurrently. Early ZnO and MOTRAS records contain a mix of saved series, missing tuples and port failures. They are preserved as historical records. Their provenance is insufficient for wavelength calibration.

### Entry 02 · Why a kinetic trace could be empty

| Record | Observation | Decision |
|---|---|---|
| [12:43](archive/2026-12-27/experiments_data/exp_20261227_124307_87edb2.json) | The early 500 nm attempt ended with only BUSY from PTHCLG and zero valid points. | Allow enough time for slow controller operations. |
| [12:54](archive/2026-12-27/experiments_data/exp_20261227_125438_f2dd6b.json) | A longer wait produced BUSY and READY, still without a numeric sample. | Waiting longer could not turn a status reply into a detector result. |
| [13:06](archive/2026-12-27/experiments_data/exp_20261227_130633_9e0c35.json) | RDABS yielded 30 readings. The plotted channel ranged from 0 to 1. Sample D₂ was 35–36 counts and sample dark 34–36. | Retain every channel and identify the plotted one. |
| [13:14](archive/2026-12-27/experiments_data/exp_20261227_131425_b237cb.json) | Background run, 30 readings. Sample HCL stayed at 0. Sample D₂ was 35 and its dark channel 34–36. | There was little evidence of light above the dark level in this configuration. |

**Why the plot showed 0–1.** The displayed values tracked the HCL channel. They were counts. A one-count signal can be real noise on a dark channel. Rescaling it to fill the chart would make the trace look stronger without recovering optical information. We made detector selection explicit and retained the other channels.

The supplied vendor application was `D:/API Build (2)/API Build/AASGUI.jar`. We used its command classes and tuple parsing as protocol evidence. The JAR describes how the vendor client talks to the controller. It does not supply the controller firmware, an encoder reading or a detector rating.

### Entry 03 · D₂ illumination and the gain experiment

The operator switched on the D₂ source externally. We kept lamp control separate from detection and compared the recorded spectra in raw steps first.

| Capture | Step order | Points | Main use |
|---|---:|---:|---|
| [13:24 exploratory sweep](d2_checks/20261227_132402/full_log.csv) | 11999 → 7000 | 5,000 | Historical search. It extended outside the later operating range. Do not reuse its bounds as a current method. |
| [13:39 wide sweep](d2_checks/20261227_133933/summary.json) | 9999 → 2000 | 8,000 | Main unsaturated trace. Minimum 32, maximum 272 at step 3056, mean 77.161625. |
| [14:00 EHT 600 comparison](d2_checks/20261227_140052_eht600/serial.csv) | 9999 → 2000 | 8,000 | 2,788 positions met the software clipping criterion. The capture script subsequently requested EHT 300. |

The wide capture ended at 865.525 s. Its first and last spectral points arrived at 124.402 and 865.513 s. The measured spacing in time was approximately **92.65 ms per step** over 7,999 intervals. This explains the long gap before a spectrum appears. This capture did not issue its own EHT change, so its file alone cannot certify the starting voltage.

**Calculated** · 2,788 / 8,000 = **34.85%** of the high-gain trace clipped. Increasing gain raised the readings and lost peak information. We retained the high-gain capture as a diagnostic and used the lower-signal wide capture for the provisional wavelength fit. The current application input ceiling is 600 V. That number is a software constraint, not a recommendation for a particular tube.

### Entry 04 · From raw steps to a reference axis

We originally explored a nominal 10 steps/nm and then a direct assignment to two candidate D₂ lines. The supplied file `D2 lamp on BaSO4.txt` changed the reference decision. Only its 240–800 nm section was retained. We matched two features to motor coordinates and reserved a third as a check. Section 4 gives the exact values and limitations.

A short scan appeared displaced by about **1,568 steps** relative to another scan. That discrepancy was large enough to question registration between runs. We did not estimate a permanent offset from it, rewrite controller memory, or conclude that the optics were misaligned. The archived traces do not isolate the cause.

### Entry 05 · Rebuilding the operator workflow

Classic supplied the original working concepts. Studio brought experiment creation, saved runs, role selection, explicit lock and preview, kinetics, raw and derived exports, comparison buffers, notes, channel selection, peak windows and status reporting into one page. The [Classic view](http://127.0.0.1:8000/experiment?view=classic) remains available for earlier workflows. Use Studio for the current calibration and kinetic controls.

The design took its cream background, black type, orange accents and fine rules from the supplied Setu presentation. The page follows the order **Method → Signal monitor → Analysis**. The default technique is Spectrum recording. Luminescence presets record experimental context. The optional Arduino panel handles external readings and commissioned commands separately.

The progression was deliberate. A chart can display a trace before it knows the optical geometry, but it cannot compute defensible absorbance without an appropriate reference. Studio therefore keeps raw measurements and derived analysis separate.

## 3. The lock investigation

### Entry 06 · The most important correction

The controller accepted the original wavelength request even when the operator heard no motion. We first converted the calibrated target to a nominal controller wavelength. The [18:46 experiment](archive/2026-12-27/experiments_data/exp_20261227_184658_efb96a.json) shows why that assumption failed. For a 500 nm target, `<GOTOWV,536.6>` returned BUSY then READY in approximately 0.106 s, without a step echo. A completed 60-point trace showed that readings could arrive. It could not establish where the monochromator was.

| Evidence | What we learned |
|---|---|
| Vendor `arduino/GotoWavelength` and `arduino/GotoStep` | Wavelength and integer-step positioning are distinct commands. |
| Vendor `faces/WorkFlow_Page1` | Its automated read workflow can go directly to a step or seek zero before going to a step. The step field is populated from an integer. |
| **18:54:08**, live step-only check | `<GOTOST,5366>` took **32.698 s** to return BUSY → READY. The operator confirmed movement. The first movement was away from the expected zero direction. |
| Vendor `arduino/SeekZero` | Seeking zero has its own command. A direct step move had skipped this stage. |
| **19:02:33**, live home-only check | `<SEEK0>` returned **BUSY → SPECZERO → READY** in **82.591 s**. The operator confirmed movement toward zero. No subsequent target was sent in that check. |
| Vendor `SetWvMotorForwardBit` | A separate direction setting exists. Its correct value for this instrument was unknown. The zero check worked without changing it, so we left it alone. |

**Decision.** A fresh lock first seeks the zero reference. Only after the expected home response does it issue the calibrated integer target. A failed home must prevent the target move. We did not reverse the motor wiring, mirror the wavelength axis, write the direction bit, or overwrite the controller calibration.

### Entry 07 · Later evidence of the full sequence

[Experiment 19:07 · run_01e1ca61](archive/2026-12-27/experiments_data/exp_20261227_190717_ec416a.json) is the strongest saved evidence for the corrected sequence. Its positioning record contains the following exchange.

```text
Requested optical wavelength     500.000 nm
Profile                          D₂ on BaSO₄, axis offset 0
TX                               <SEEK0>
RX                               BUSY → SPECZERO → READY
Home phase                       22.228 s
TX                               <GOTOST,5366>
RX                               BUSY → READY
Combined positioning time        54.926 s
Target phase by subtraction      32.698 s
Step echo                        absent
Mechanical position verified     false
```

The time of 54.926 s already includes the home phase. The kinetic run reused that lock. Its selected sample D₂ channel yielded **29 points**, from 0.5913 to 28.6157 s, against a requested 60 s duration and a 1 s interval. Its final status was **stopped**. The sample and dark readings were close. This is useful evidence for command execution and timing. Neither the physical wavelength nor a usable optical signal at 500 nm was independently demonstrated.

### Current lock behavior

```text
Target in nm + selected fit
           ↓
Check finite values, wavelength limits and motor travel
           ↓
Matching acknowledged lock on this port, same step, age < 120 s?
   yes → reuse for acquisition
   no  → SEEK0 → BUSY / SPECZERO / READY
                     ↓
              GOTOST,integer_step → BUSY / READY
                     ↓
        Preview one reading OR start the timed series
```

- **Lock wavelength** requests positioning. The Studio lock button sends no EHT change and takes no detector reading.
- **Preview** requires a recent matching lock. It requests one RDABS reading and does not save a run.
- **Start acquisition** can perform the positioning sequence itself, then apply the requested EHT and read the selected channel. A matching recent lock avoids a second positioning cycle.
- Home and target each have their own timeout, normally 180 seconds. A missing home marker, unexpected payload, controller error or mismatched step echo interrupts the sequence. A target without an echo is accepted as a controller acknowledgement only.
- The transport field `zero_offset_nm` in these Studio kinetic records equals `step / 10 − requested_nm`. The API reconstructs the step from this field. At 500 nm the legacy field `effective_lambda_nm` can therefore read 536.6. **Do not report 536.6 nm as the measured wavelength or add 36.6 nm again.** Read `target_lambda`, `positioning.command`, the selected profile and its anchors together.
- The 120-second reuse interval is a software rule. It provides no feedback on slippage, backlash or optical drift. A reconnect invalidates prior positioning assumptions.

## 4. Wavelength calibration

### What we are calibrating

The motor moves in integer steps. Calibration assigns an estimated wavelength to a step by comparing peaks with known wavelengths. This is independent of detector gain, intensity calibration, blank subtraction and spectral resolution.

The primary reference is the supplied **D₂ lamp on BaSO₄** file. Its [retained data](d2_checks/reference_comparison/reference_240_800.csv) contain **2,032 points from 240.103 to 799.744 nm**. The allowed file window was 240–800 nm. The data are a measured reference spectrum, not a certified list of atomic line positions. The source, reference material, collection geometry and instrument response can all influence apparent maxima.

| Role | Motor centroid | File peak | Fitted wavelength | Residual, fitted minus file |
|---|---:|---:|---:|---:|
| Lower anchor | 5192.519 | 482.180 nm | 482.180 nm | 0 by construction |
| Independent check | 6127.969 | 576.684 nm | 578.080 nm | +1.396 nm |
| Upper anchor | 6858.305 | 652.952 nm | 652.952 nm | 0 by construction |

The [comparison builder](build_d2_reference.py) searches the reference within 475–490, 570–583 and 646–660 nm. The motor windows are centered at 5192, 6127 and 6858. It estimates the local background from a median 25–45 steps from the center and computes a positive, background-subtracted centroid within ±16 steps. The endpoints determine the fit. The middle observation stays out of the fit.

[Result summary](d2_checks/reference_comparison/summary.json) · [Side-by-side CSV](d2_checks/reference_comparison/comparison.csv) · [Wide sweep with candidate axes](d2_checks/reference_comparison/wide_provisional.csv) · [Offline comparison](d2_checks/reference_comparison/D2_comparison.html)

### Calculation by hand

Let **S** be the motor position, **λ** the wavelength in nm, **A₁** the slope in nm per step, **A₀** the intercept in nm and **δ** the optional axis offset in nm.

```text
A₁ = (λ₂ − λ₁) / (S₂ − S₁)
A₀ = λ₁ − A₁ × S₁

λ(S)          = A₀ + A₁ × S + δ
target step   = round((λtarget − A₀ − δ) / A₁)

BaSO₄ fit     A₁ =  0.1025173885933761 nm/step
              A₀ = −50.14349060191279 nm

500 nm, δ = 0
S = (500 + 50.14349060191279) / 0.1025173885933761
  = 5366.343… → 5366 steps
λ(5366) ≈ 499.965 nm
```

The 0.035 nm rounding difference is a calculation within this model. It is **not** an accuracy claim. The independent error is much larger. **A₀** is the intercept, **Å** is the ångström, and 1 nm = 10 Å. Extrapolating the fit to λ = 0 is mathematical only. The resulting step is not the controller's physical zero and must never substitute for SEEK0.

The earlier estimate `λ ≈ 0.10211398 × S − 44.22876` assigned candidate peaks to 486.0 and 656.1 nm. It remains part of the investigation history. The nominal `S / 10` scale was another early assumption. Studio defaults to the file-based fit. Beware of charts made before the change or exported with another display axis.

**Three different ranges matter.** The file spans about 240–800 nm. The two matched peaks bracket only 482.180–652.952 nm. The current software permits motor bounds of 2000–10000. Points outside the anchors use extrapolation even when they fall inside the file. Shading indicates this distinction. Neither extrapolation nor accepting an input proves optical coverage.

### Recalibration with a lamp

1. Identify two isolated, well-separated lines of known wavelength. Record the lamp identity, stated line wavelengths, source of those values, slit width and optical path. Reserve a third line for a check.
2. In **Spectrum recording → Recalibrate with a lamp**, select a completed single sweep or choose **Prepare calibration run**. Preparation changes the setup without starting the motor.
3. Inspect the raw range and approved conditions. For a new run, acquire an unsaturated Fast spectrum containing both lines and enough baseline on each side.
4. Enter the two wavelengths in increasing order. For the supplied file use **Fill D₂ on BaSO₄ lines**. With another source or shifted peaks, read approximate steps on the motor-step plot. Use separate search windows.
5. Choose **Find peaks & calculate**. The search checks coverage, clipping, prominence and ambiguity. The default radius is 45 steps. Inspect the proposed centroids. A visually plausible peak can still be the wrong line.
6. Choose **Save & use lamp fit** to apply the reviewed result. To make it the startup choice, also choose **Use this fit for future runs**. Check the offset before saving. **Restore BaSO₄ default** returns the preferred profile to the supplied reference.
7. For known step coordinates, use **Manual calibration** directly. Enter two increasing step/wavelength pairs. Reuse the same fit for blank, reference and sample. The calculator is informational and cannot move the instrument.
8. Verify independent lines and repeat after homing. Record the signed error for each check. Never silently relabel an old result. Keep its original raw steps, original fit and any new analysis axis.

Changing the centroid half-width between 10 and 24 steps in the archived calculation gave a middle-line residual of about +1.365 to +1.410 nm. This checks sensitivity to the analysis window alone. It cannot explain the much larger run-to-run shift. More digits in the fit do not establish more accuracy.

## 5. Resolving power and line width

### What the existing spectrum tells us

| Quantity | Meaning | Current evidence |
|---|---|---|
| Sampling interval | Wavelength increment assigned to one motor tick | About 0.102517 nm/step on the provisional scale |
| Wavelength error | Difference from an independent known feature | +1.396 nm at the unused file feature |
| Repeatability | Agreement of repeated line centers under the same conditions | Open, with a historical registration discrepancy |
| Apparent FWHM | Measured width at half height above local background | Two examples below |
| Instrumental resolution | Response width for a sufficiently narrow isolated line at a stated slit setting | Open |

For the [saved wide sweep](d2_checks/20261227_133933/spectrum.csv), use the median side background B, raw peak P, and crossing level H = B + (P − B)/2. Move outward on each side of the peak until H is bracketed. Interpolate between adjacent points.

```text
crossing = Sₐ + (H − Iₐ) × (Sᵦ − Sₐ) / (Iᵦ − Iₐ)
FWHM in nm = |A₁| × |right crossing − left crossing|
Resolving power R = λcenter / FWHM
```

| Feature assignment | B | P | H | Left step | Right step | Apparent FWHM |
|---|---:|---:|---:|---:|---:|---:|
| 482.180 nm | 53.5 | 82 | 67.75 | 5183.688 | 5200.875 | 1.762 nm |
| 652.952 nm | 41 | 109 | 75 | 6851.273 | 6865.857 | 1.495 nm |

These widths include the light source, optics, slit, detector response and any blending. They should appear in a report as **observed feature widths**. They are insufficient to certify a single resolution for the spectrometer.

### Resolution experiment to perform

Use an independently characterized narrow-line source suitable for the wavelength region, such as an appropriate emission calibration lamp. The source width should be small compared with the measured instrument response. Record an isolated peak at native spacing with an unsaturated maximum, stable baseline and multiple points across the line. Export every step. Keep unsmoothed data. Repeat at least three times as a proposed initial check and compute FWHM separately for each sweep before averaging. Report mean, spread, slit settings, wavelength, source, gain and scan direction. Repeat in other spectral regions and with other slit widths if available. If a peak spans too few samples, report that limitation.

For the measurement principle see [Ibsen Photonics, transmission-grating spectrometer design](https://ibsen.com/wp-content/uploads/Transmission-grating-based-spectrometer_Ibsen-Photonics_2023.pdf#page=3). This journal describes an offline calculation and a proposed experiment. The dashboard does not automatically certify resolution.

## 6. Measurement recipes

### Choose the question before the plot

| Technique | What to record | Interpretation and limits |
|---|---|---|
| Spectrum recording | Source, slit, sample, optical path and geometry | Use raw counts first. Select transmission, reflection or emission according to the actual bench. |
| Photoluminescence (PL) | Excitation wavelength, power, filters and collection geometry | Record emitted signal versus detection wavelength or time. Examine scattered excitation and substrate background. |
| Electroluminescence (EL) | Device, bias, current, compliance and timing | Correlate light with measured electrical conditions. The technique choice alone does not energize the device. |
| Thermoluminescence (TL) | Preparation, dose if applicable, temperature history and heating conditions | Kinetics is the default. Use a matched temperature trace for a glow curve. A time series alone is insufficient. |
| Cathodoluminescence (CL) | Beam energy, current, exposure and vacuum context | The dashboard records optical and method data. An electron beam and vacuum system require their own controls. |
| D₂ verification | Lamp identity, warm-up, slits, reference and gain | Compare raw peaks with the archived file. Preserve independent check lines. |

**Geometry** describes the path light takes. **Signal** selects detector counts or intensity in arbitrary units. In the current software they use the same detector values before the selected correction. Absolute optical power, radiance and quantum efficiency require separate calibration.

### Spectrum workflow

1. Create or select one experiment. Give each run a descriptive name. Record source state, slit settings, specimen, geometry and operator.
2. Choose **Spectrum scan**. Set the scale, axis offset, bounds and output spacing. Review the predicted motor positions. Enter ascending bounds. The physical sweep runs from the exclusive upper step minus one down to the lower step.
3. Select **Fast** for one pass or **Slow** for two passes averaged at matching steps. The motor speed per pass is unchanged. Entering a coarser output grid reduces displayed points. The device still traverses the native steps.
4. For ratios, keep the same optical arrangement and record **Blank / dark → Reference / background → Sample**. Confirm the role and sample identity before each acquisition. Recheck the calibration when changing roles. An emission-only trace can be acquired without ratio references.
5. Inspect the live plot. Check baseline, clipped positions, signal above dark, total point count and final status. The screen can order the wavelength axis low to high while the instrument physically scans high to low.
6. Use **Run comparison** to select compatible data. Save notes and export. Do not combine runs after optical changes, uncertain positioning or gain changes without first re-establishing appropriate reference measurements.

**Worked grid.** At zero offset the 240–800 nm request becomes lower bound 2830 and exclusive upper bound 8293. One pass contains 5,463 native positions from 8292 down to 2830. The model assigns the endpoints approximately 799.931 and 239.981 nm. A 0.2 nm request rounds to two steps, about 0.205035 nm. A smaller requested spacing cannot create intermediate detector readings.

For a completed Slow scan, keep both raw passes. The first pass has its own count in `y`. On pass 2, `raw` is the second measurement and `y` is the same-step mean. Check for drift between passes before using the mean. A stop can leave only one pass or part of a second.

### Kinetic workflow

Choose **Fixed wavelength kinetics**, the fit, target in nm, channel, duration and interval. Review the computed step. Select **Lock wavelength** when a preview is needed. Watch for zero confirmation and target acknowledgement. Select **Preview** only when a detector read is intended. Check source conditions before starting a timed run.

The service plots response time relative to acquisition start. An interval is a request, not a promise of evenly spaced samples. Serial latency and integration time can limit the achievable rate. Use the saved time column for fitting. A 60 s run with a requested 1 s interval must still be checked for actual timestamps and completion.

### Blank, reference and sample mathematics

Let S be the sample count, B a matched dark reading, R the appropriate reference count and ρstd the reference reflectance expressed as a percentage. With no dark correction, set B = 0 in these equations.

| Output | Calculation | Valid use |
|---|---|---|
| Corrected signal | S − B | A matching dark or appropriate background subtraction |
| Transmission fraction | f = (S − B) / (R − B) | Matched transmission path with R − B > 0 |
| Transmittance | 100 f | Percent transmission |
| Absorbance | −log₁₀(f) | Transmission geometry and f > 0 |
| Reflectance | ρstd f | Reflection geometry and a matching standard |

**Worked software test.** B = 10, R = 110 and S = 60 give f = 0.5. The transmission result is 50%, and absorbance is 0.30103 AU. In a separate reflection setup with a 98% standard, the result is 49%. These were synthetic browser-test values. They do not describe a measured specimen.

- A dark trace is collected with light blocked. A solvent or substrate blank used as an optical reference has a different purpose. Do not subtract it twice.
- A reference selected for luminescence background comparison is not automatically suitable for division. Using a sample's own maximum as a transmission reference would erase the physical meaning of the ratio.
- The reflection calculation accepts one standard percentage over the entire range. For a wavelength-dependent certified standard, retain the raw data and apply its tabulated correction separately. The supplied D₂ trace does not establish an absolute BaSO₄ reflectance percentage.
- Spectra pair by motor step. Kinetic comparisons use the mean of the reference and dark runs. A drifting reference can bias that result. Overlays help inspect raw differences.
- Invalid denominators, missing matches, saturated values in corrected calculations and non-finite results can create gaps. Investigate the cause. A missing point is not a zero. Subtracting the minimum is a display baseline and is unavailable for ratios.

### Detector protocol in one example

A captured RDABS payload was `3,0,0,0,45,0,45`. The parser reads the last six integers in a fixed order. A seventh leading value records integrations when present.

| Integrations | Reference D₂ | Reference HCL | Reference dark | Sample D₂ | Sample HCL | Sample dark |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 0 | 0 | 0 | 45 | 0 | 45 |

Sample D₂ minus sample dark is zero in this example. The six channel names refer to fields reported in a single reply. The experiment roles are separate runs. Choosing a reference role does not switch the detector hardware. Spectrum sweeps instead use the third value from each returned three-field tuple.

## 7. External controller

The MOTRAS connection is dedicated to the spectrometer. The optional accessory controller is a **separate Arduino Uno R3 or classic Nano with ATmega328P** at 115200 baud. No external board or physical actuator was verified during the recorded development work. Do not upload the accessory sketch to the spectrometer.

[Complete controller guide](CONTROLLER.md) · [Firmware](SmartLabControl/SmartLabControl.ino) · [Configuration](SmartLabControl/Config.h) · [Disabled profile worksheet](controller.template.json) · [Controller archive](https://github.com/0xr4j/smart-lab-spectrometer/releases/download/v1.0.0/SmartLab-Controller.zip)

### What is implemented and what remains conditional

| Channel | Design | Current boundary |
|---|---|---|
| RTD | MAX31865, PT100, 430 Ω reference, three-wire defaults | Match the actual probe, lead configuration and reference resistor. |
| Thermocouple | MAX31856, type K default | Verify thermocouple type, polarity and usable range. |
| Temperature control | Heater SSR command, selected feedback sensor and trip logic | Disabled. The −200 to 800 °C design envelope does not qualify an actual heater or probe. No active refrigeration was established. |
| Light | Duty request to a compatible external light driver | Disabled. Does not operate D₂ lamp ignition. |
| External supply | Separate binary SSR enable | Disabled. It does not regulate voltage. |
| Electrical bias | Keithley 2400 over isolated RS-232 or 2450 native SCPI through an isolated UART-to-Ethernet gateway on TCP 5025 | One model at a time. Mock replies only. No direct USB-host or GPIB path. |
| Electric field | E ≈ V / d for plate spacing d in cm, producing V/cm | Estimated from geometry and terminal voltage. Local specimen field may differ. |
| Magnetic field | Requested coil current and optional TMAG5273 Z-axis measurement | Disabled. Current command and measured field are separate. No closed-loop field regulation. |
| Excitation monochromator | External STEP/DIR driver, home input and independent fit | Disabled. Needs its own validated mechanical limits and optical calibration. |

### Pin allocation recorded in the project

| Pins | Role |
|---|---|
| D0 / D1 | USB serial link to host |
| D2 / D3 | Keithley interface RX / TX |
| D4 / D7 | Permit sense / common enable request |
| D5 / D6 | Light driver / regulated coil driver requests |
| D8 | Excitation home input |
| D9 / D10 | MAX31865 / MAX31856 chip select |
| D11–D13 | Shared SPI |
| A0 / A1 | Heater / auxiliary supply commands |
| A2 / A3 | External excitation step / direction |
| A4 / A5 | I²C for optional Hall sensor |

The pin table documents software assignments. It is not a wiring diagram. The shipped [Config.h](SmartLabControl/Config.h) has commissioning false, outputs disabled and actuator limits unset. The server additionally requires a verified local profile via `SMARTLAB_CONTROLLER`. The usable channels are the intersection of installed firmware capabilities and approved profile settings. Simulation fixtures contain arbitrary test values.

Use the [commissioning checklist](CONTROLLER.md#commissioning) before connecting real equipment. It covers independent permits, insulation, protection, communication loss and dummy loads. Spectrometer **Stop** and accessory **All outputs off** have different scopes. Neither is evidence of zero physical energy. The firmware and web interface are not an emergency isolation system.

## 8. Synchronization

The practical question is “Which temperature, voltage or field reading belongs to this detector point?” The software associates readings in time. There is no shared hardware exposure trigger.

1. Attach the external board on its own port. Confirm its identity, firmware and measured channel. Enable **Synchronize Arduino readings** and select the sensor defining the match.
2. Studio records a UTC origin and uses a monotonic clock for elapsed time. The detector timestamp corresponds to the numeric line arriving at the host. TIME1 supplies board ticks and sensor completion ticks. The host estimates report time at the midpoint of the serial round trip and subtracts sensor age.
3. **Previous** selects the most recent qualifying reading. **Nearest** may use a later sample during final saving. Live traces use previous matches. Export after the completed run is saved.
4. The default maximum absolute gap is 750 ms. An out-of-window reading is rejected. Preserve blanks. Check repeated sample IDs, rejected matches, actual sample cadence and sensor faults.
5. The optional stability check waits for measured values to remain within tolerance for a specified hold time. It does not drive an output. For kinetics, positioning can occur before stability is checked. A spectrum can still require positioning afterward.

The saved fields include `point_id`, `host_s`, `sync_channel`, `frame_id`, `sample_id`, `sample_s`, `sync_delta_ms`, `rtt_ms` and `sync_quality`. Positive delta means the matched sensor reading came later. Repeated frame IDs indicate reuse. Other sensors in that frame may have different conversion times. USB buffering, detector integration, sensor conversion and clock drift limit the interpretation. The configured matching window is not a timing accuracy measurement.

For a TL study, retain counts versus time as primary data, join accepted temperature samples, and inspect the actual temperature ramp before plotting counts versus temperature. A synchronization gap must remain visible.

## 9. Software map

### Where a measurement goes

```text
Studio form → validated run request → exclusive run worker
    ├─ Spectrum  → SCNSTR → STEHT → PTHCLG → step tuples
    ├─ Kinetics  → reuse lock or SEEK0 then GOTOST → STEHT → RDABS
    └─ Optional  → independent sensor frames → software time matching
                         ↓
       Server-sent events → live graph and status
                         ↓
       Experiment JSON → reload → analysis → CSV / JSON
```

The operations above describe code paths. They are not commands to paste into a serial console.

| Component | Owner and purpose |
|---|---|
| [server_standalone.py](server_standalone.py) | FastAPI entry point, local host restrictions, read-only mode, storage root and acquisition callbacks |
| [portable.py](portable.py) | Standalone launcher, exclusive local socket, browser startup, writable directory check and validated calibration file |
| [studio.html](motras_experiment_gui/studio.html) | Current UI, calibration preview, lamp peak search, run configuration, streaming, plot transforms and exports |
| [ui_experiment.html](motras_experiment_gui/ui_experiment.html) | Classic interface and embedded historical comparison view |
| [experiment_routes.py](motras_experiment_gui/experiment_routes.py) | API models, experiment store, instrument gate, lock state, worker lifecycle, errors, streams and saved results |
| [serial_manager.py](motras_experiment_gui/serial_manager.py) | Serial port lifecycle and shared lock |
| [sweep.py](motras_experiment_gui/sweep.py) | Linear scales, integer bounds, serial exchange, descending-step validation and pass averaging |
| [motras_hardware.py](motras_experiment_gui/motras_hardware.py) | Energy parsing, acquisition timing and raw replies |
| [motras_acquisition_helper.py](motras_acquisition_helper.py) | Separate direct-session helper. Never run alongside the connected dashboard. |
| [accessory.py](motras_experiment_gui/accessory.py) | Board identity, channel capabilities, commissioning checks and serial actions |
| [synchronization.py](motras_experiment_gui/synchronization.py) | Sensor timeline, rollover, stability window and final matching |
| [build_d2_reference.py](build_d2_reference.py) and [export_provisional.py](export_provisional.py) | Offline reference comparison and candidate wavelength exports. Rebuilding can overwrite generated comparison files. |
| [SmartLabBench](SmartLabBench/SmartLabBench.ino) | Legacy SL1 bench simulator. Simulated sensor readings must remain labelled even if paired with a real detector trace. |
| [build_portable.ps1](build_portable.ps1) and [SmartLab.spec](SmartLab.spec) | Build instructions and generated PyInstaller specification |
| [STUDIO.md](STUDIO.md) and [CONTROLLER.md](CONTROLLER.md) | Short operating guide and detailed accessory commissioning notes |

The `backup_old/` directory contains earlier implementations. Inspect the active modules above before patching code. The `tmp/`, `build/`, `.venv/` and `.packenv/` directories contain development artifacts or environments. The original JAR and the Java inspection dependencies are outside the portable distribution.

### API landmarks

All paths below are relative to the local server. Reading status and starting an operation are different actions. The read-only server rejects writes.

| Purpose | Method and path |
|---|---|
| Read-only flag and capabilities | GET `/api/offline`, GET `/api/studio/info` |
| Saved reference traces | GET `/api/studio/saved/wide` or `/api/studio/saved/high` |
| Experiment list and document | GET `/api/experiments`, GET `/api/experiments/{exp_id}` |
| Experiment creation and analysis | POST `/api/experiments`, PUT `/api/experiments/{exp_id}/analysis` |
| Serial status | GET `/api/experiments/serial/status` |
| Firmware query | POST `/api/studio/firmware` |
| Connection and positioning | POST under `/api/experiments/serial/` for `connect`, `disconnect`, `seek-zero`, `lock-wavelength` or `preview-reading` |
| Acquisition | POST `/api/experiments/{exp_id}/runs/start`, POST `/api/experiments/{exp_id}/runs/{run_id}/stop` |
| Live updates | GET `/api/experiments/{exp_id}/runs/{run_id}/stream` |
| Accessory actions | POST `/api/studio/accessory` |
| Portable fit file | GET or POST `/api/portable/calibration`, EXE only |

### Serial details that prevent recurring bugs

Frames use angle brackets and CRLF. The scan path requires the expected start echo and descending positions. It keeps the second tuple field as controller data and treats the third as the raw signal. A completed [wide serial log](d2_checks/20261227_133933/serial.csv) is available for replay. A status-only reply must never create fabricated samples.

| Operation | Software behavior at this snapshot |
|---|---|
| Positioning | Reject pending serial data, require BUSY and READY, validate SPECZERO for home and reject mismatched target echoes. |
| Spectrum | Start bound acknowledgement can take up to 180 s. Apply EHT, wait approximately 2 s, then receive the sweep with an 1800 s exchange limit. In-flight data must drain before another command. |
| Kinetics | After positioning, apply EHT and wait approximately 0.35 s. The code enforces at least 0.25 s between requested samples. A response can take longer. |
| RDABS | Wait up to 120 s for a terminal status. After a READY without a reading, the code permits up to 10 s for delayed numeric data. Reject ambiguous bursts, malformed lines and stale input. |
| Stop | Can suppress subsequent actions or passes. It cannot guarantee immediate interruption of an in-flight hardware transaction. |

### Records worth keeping

- The authoritative per-experiment file is `experiments_data/exp_*.json`. Retain the entire document, including all run IDs, run status, parameters, raw points, errors, positioning and synchronization metadata when present.
- **Raw CSV** preserves measurement order and the native motor positions when available. **Plot CSV** follows the viewing scale, grid and applied processing. **Run JSON** retains the selected run and analysis details. Record which file was used in a figure.
- In a spectrum, `step` is the motor coordinate and `x` uses the run axis. In kinetics, `x` is elapsed seconds. Do not interpret it as wavelength. For legacy records, inspect fields directly before joining files.
- Changing the display scale does not rewrite the physical history. Retain the coefficient pair, axis offset, role, geometry, EHT, slit setting, reference IDs and any excluded regions with a derived result.
- A failed run may retain useful raw data for diagnostics. Keep it separate from completed measurements. Do not fill an unobserved scan tail with zeros.

## 10. Verification

### What has been checked

| Evidence | Result and boundary |
|---|---|
| Physical COM12 | A firmware response, energy tuples, descending sweeps, zero acknowledgement and target acknowledgement were recorded. Communication alone does not verify absolute wavelength. |
| Operator at instrument | Motion with integer-step positioning and movement toward zero during SEEK0 were confirmed. |
| [Studio tests](test_studio.py) and [timing tests](test_sync.py) | 14 tests passed covering saved replies, calibration, grid conversion, controller checks, routes and matching behavior. |
| [Kinetic offline tests](test_kinetic_offline.py) | Fake serial tests cover missing or unconfirmed replies, wrong echoes, a home reply missing SPECZERO, delayed numeric data and invalid samples. |
| [Workflow tests](test_workflow.py) | Isolated Chrome session checks role grouping, ratio arithmetic, lamp fit, clipping rejection, manual preference, calibrated lock, preview, reuse and exports. |
| [Browser preview](test_preview.py) and [simulated live UI](test_live_ui.py) | Checked saved data, Arduino panel and simulated stream behavior during development. |
| [Firmware builds](test_control_build.py), [host tests](test_control_host.py), [bench test](test_bench.cpp) | Build and simulation coverage. No evidence of commissioning with actual equipment. |
| [Portable smoke test](test_portable_exe.py) | EXE launched twice from temporary folders with Python absent from the launch PATH. The saved 8,000-point trace loaded, an experiment was created and a synthetic fit transferred to a fresh browser. No serial connection was opened. |
| **Open** | Second physical Windows computer, actual board synchronization, electrical outputs, motor repeatability, optical line accuracy and instrumental resolution. |

### Developer reproduction

Use a terminal in `SmartLabSpectrometer`. The following checks use test data. The browser workflow requires Playwright and Chrome. The kinetic script also checks JavaScript syntax using Node.js. The server test client requires its test dependencies.

```powershell
.venv\Scripts\python.exe -m unittest test_sync test_studio -v
.venv\Scripts\python.exe test_kinetic_offline.py
.venv\Scripts\python.exe test_workflow.py
.venv\Scripts\python.exe test_live_ui.py
.venv\Scripts\python.exe test_portable_exe.py
```

For a separate preview, use a dedicated terminal. The environment variable below applies to that shell. Keep it separate from the main server.

```powershell
$env:SMARTLAB_OFFLINE = "1"
.venv\Scripts\python.exe -m uvicorn server_standalone:app --host 127.0.0.1 --port 8001 --workers 1
```

Open [the preview](http://127.0.0.1:8001/experiment) or run `test_preview.py` from another terminal. For development on a fresh machine, the launcher checks FastAPI, Uvicorn, Pydantic 2 and PySerial. Developer test dependencies are additional. Use the EXE for ordinary operation.

### Release record

The portable build used Windows x64, CPython 3.12.16 and PyInstaller 6.22.3. The build script uses a separate `.packenv` and produces a console EXE. With a closed distribution copy, run `& .\build_portable.ps1` and repeat the smoke test. The script can replace the EXE. Back up the previous release first. Test calibration transfer without copying any simulated test profile into a real installation.

| Field | Value at journal creation |
|---|---|
| Binary | [dist/SmartLab.exe](https://github.com/0xr4j/smart-lab-spectrometer/releases/download/v1.0.0/SmartLab.exe) |
| Size | 16,557,604 bytes |
| SHA-256 | `E126D25CA347A406A924888107EE5F99EC90BF8C923377BE24CE688DD06F95C7` |
| Installation boundary | Local browser, Windows serial driver and writable storage required. No separate Python installation for the EXE. |

The checksum identifies the inspected binary. A later rebuild can change it. Use `Get-FileHash .\dist\SmartLab.exe -Algorithm SHA256` when comparing copies.

## 11. Fault finding

### Entry 08 · The recurring serial interruption

Three later scans requested the same 2440–8293 motor bounds. Each should have produced **5,853 points** in one pass. Each began at 8292, and all three saved the Windows error `ClearCommError failed (PermissionError(13, 'The device does not recognize the command.', None, 22))`.

| Record | EHT setting recorded | Last step | Points retained | Missing from expected pass |
|---|---:|---:|---:|---:|
| [18:30](archive/2026-12-27/experiments_data/exp_20261227_183011_629a33.json) | 500 | 4779 | 3,514 | 2,339 |
| [18:40](archive/2026-12-27/experiments_data/exp_20261227_184029_fb5713.json) | 320 | 6155 | 2,138 | 3,715 |
| [19:07 second run](archive/2026-12-27/experiments_data/exp_20261227_190717_ec416a.json) | 300 | 2694 | 5,599 | 254 |

The exception came from the Windows serial path. It is different from a controller returning a text frame such as UNKNOWN COMMAND. The varying stop point does not identify a fixed bad motor position. There is insufficient evidence to attribute this to EHT, firmware, the USB adapter, a driver, a cable or an operator disconnect.

**Recovery procedure.** Preserve the failed JSON and note the time, last step, PC state and what the motor was doing. Confirm physical idle before reconnecting. Check Windows device presence and corresponding event logs, USB cable seating, power stability and whether another application owns the port. Change one factor at a time. Reconnect only after the hardware is idle. On the next authorized run, compare expected and actual positions and retain the last serial messages. Do not automatically restart a failed sweep or append a second sweep as if it were continuous.

### Symptom guide

| Symptom | First check | Interpretation |
|---|---|---|
| EXE exits or says port busy | Look for another Smart Lab server on 8000 | Use one server. Close the existing one only after acquisition and hardware are idle. |
| EXE cannot load the fit | Check folder write access, file name and JSON format | Preserve the original file. Recover a known-good export and check both anchors before use. |
| COM12 absent | Identify the adapter in Windows and refresh ports | The port number may have changed. Do not choose the Arduino by mistake. |
| Port open, no detector reading | Check the run error and RDABS reply sequence | READY alone contains no measured value. Avoid repeatedly sending read commands during a pending operation. |
| Motor moves away from zero first | Verify the active software has the zero-first sequence and inspect saved home data | Stop further attempts if physical motion is unexpected. Never guess a direction bit. |
| Motor silent after Start | Check for a reused recent lock, the target step, server version and status | No extra positioning is expected for a matching fresh lock. A target acknowledgement alone cannot prove motion. |
| Signal near zero or flat | Inspect all detector channels, dark level, source state, slit and optical path | A wrong channel, low light and clipping require different remedies. Never infer the required detector voltage from a chart alone. |
| No ratio trace | Check role, experiment, geometry, calibration, EHT, reference, dark and denominator | Missing or incompatible data should remain absent. |
| Scan starts slowly | Compare elapsed time with the recorded positioning delay | A blank graph before the first tuple can be normal. Inspect errors before retrying. |
| Stop seems delayed | Check the current transaction and whether the controller is still busy | Stop can wait for the current exchange. Never treat it as a hardware emergency stop. |
| External sensor trace has gaps | Inspect the board identity, sample IDs, timestamps, matching window and faults | Preserve rejected matches in the analysis record. |
| Display appears stale | Check the saved run ID and live state before refreshing | Refreshing the page does not cancel a hardware operation. Reconnect the stream instead of starting another run. |

## 12. Next lab session

The highest-value check is to demonstrate repeatable **optical position** after the zero-first lock. A clean known-line result will also make the resolution experiment interpretable. Perform physical work only under the lab's approved setup and conditions.

### Proposed acceptance sequence

- [ ] Record the instrument identity, software build, USB configuration, lamp, sample, slits, detector channel, gain and approval for the method.
- [ ] Confirm the correct port and a stable connection. Investigate the repeated Windows serial fault before relying on long scans.
- [ ] Collect a dark trace and a separate unsaturated reference with identifiable lines. Preserve native points.
- [ ] Repeat the same known-line window after independent home cycles. Record peak steps as well as nm. Compare each center with the others before fitting.
- [ ] Fit two lines and test one or more unused lines across the intended range. Agree on an acceptable residual for the intended measurement before judging success.
- [ ] Verify a kinetic target on an actual known line. Compare signal around the expected maximum with neighboring positions. A featureless source at 500 nm cannot by itself certify a 500 nm lock.
- [ ] Measure the FWHM of narrow isolated lines under recorded slit conditions. Keep data from different slit widths separate.
- [ ] Verify that a full sweep completes with no missing or duplicate steps and a terminal READY. Check the two passes independently if Slow mode is used.
- [ ] On a second Windows PC, compare the EXE checksum, transferred anchors, offset and calculated target step before connecting the same instrument.
- [ ] Treat the optional Arduino as a separate commissioning project. Validate sensor readings and time alignment against a known reference before considering actuator tests.

### Copy this page into each new lab entry

```text
Date / operator / instrument ID
Software build / computer / serial port / firmware
Scientific question and acceptance criterion
Sample ID / optical arrangement / lamp / filters / slit width
Detector channel / approved EHT / dark conditions
Scan or kinetics / requested range or target / actual motor steps
Calibration source / two anchors / A0 / A1 / offset / independent check
Home reply and elapsed time / target reply and elapsed time
Experiment ID / blank ID / reference ID / sample ID
Requested duration or points / actual duration or points / final status
Clipped or rejected points / missing sensor matches
Raw data paths / processed export / analysis choices
Observed result / uncertainty / deviations / next decision
Instrument and accessory state at handover
```

## 13. Record index

### Saved experiment inventory

The following table was generated from the project's experiment JSON files at the time of writing. A container may contain multiple runs or be empty. Counts include failed and stopped runs. Early folders span several schema versions. A completed flag describes software completion, not a scientifically validated result. The standalone D₂ capture files are indexed separately.

**24 experiment files, 57 runs** across the archive. The recorded outcomes were 13 completed, 9 stopped and 35 failed.

| File time / JSON | Experiment title | Runs | Completed | Stopped | Failed | Stored points |
|---|---|---:|---:|---:|---:|---:|
| [01:49:17](archive/2026-12-27/experiments_data/exp_20261227_014917_253592.json) | ZnO | 7 | 1 | 0 | 6 | 11 |
| [02:15:48](archive/2026-12-27/experiments_data/exp_20261227_021548_241df8.json) | ZnO | 0 | 0 | 0 | 0 | 0 |
| [02:15:53](archive/2026-12-27/experiments_data/exp_20261227_021553_48aa7c.json) | ZnO | 0 | 0 | 0 | 0 | 0 |
| [02:16:16](archive/2026-12-27/experiments_data/exp_20261227_021616_d65141.json) | Motras Live Run | 0 | 0 | 0 | 0 | 0 |
| [02:19:52](archive/2026-12-27/experiments_data/exp_20261227_021952_c2836a.json) | ZnO | 0 | 0 | 0 | 0 | 0 |
| [02:22:31](archive/2026-12-27/experiments_data/exp_20261227_022231_50d9e2.json) | ZnO | 0 | 0 | 0 | 0 | 0 |
| [02:26:15](archive/2026-12-27/experiments_data/exp_20261227_022615_2590f8.json) | ZnO | 1 | 1 | 0 | 0 | 235 |
| [02:32:15](archive/2026-12-27/experiments_data/exp_20261227_023215_b58fb8.json) | ZnO | 0 | 0 | 0 | 0 | 0 |
| [02:32:28](archive/2026-12-27/experiments_data/exp_20261227_023228_f3dede.json) | ZnO | 1 | 1 | 0 | 0 | 303 |
| [02:38:33](archive/2026-12-27/experiments_data/exp_20261227_023833_c9540a.json) | ZnO | 1 | 1 | 0 | 0 | 102 |
| [02:44:22](archive/2026-12-27/experiments_data/exp_20261227_024422_0c12a6.json) | ZnO | 1 | 1 | 0 | 0 | 235 |
| [02:53:40](archive/2026-12-27/experiments_data/exp_20261227_025340_b4f291.json) | ZnO | 2 | 2 | 0 | 0 | 388 |
| [03:05:17](archive/2026-12-27/experiments_data/exp_20261227_030517_b14ae4.json) | ZnO | 5 | 2 | 0 | 3 | 15 |
| [03:24:27](archive/2026-12-27/experiments_data/exp_20261227_032427_41198f.json) | ZnO | 18 | 1 | 4 | 13 | 1 |
| [04:55:10](archive/2026-12-27/experiments_data/exp_20261227_045510_bb0c5d.json) | Motras Live Run | 9 | 0 | 1 | 8 | 0 |
| [12:43:07](archive/2026-12-27/experiments_data/exp_20261227_124307_87edb2.json) | 500 nm kinetic diagnostic - mechanical position unverified | 1 | 0 | 0 | 1 | 0 |
| [12:54:38](archive/2026-12-27/experiments_data/exp_20261227_125438_f2dd6b.json) | 500 nm kinetic retry - 120 s timeout - position unverified | 1 | 0 | 0 | 1 | 0 |
| [13:06:33](archive/2026-12-27/experiments_data/exp_20261227_130633_9e0c35.json) | 500 nm kinetic - RDABS raw channels | 1 | 1 | 0 | 0 | 30 |
| [13:14:25](archive/2026-12-27/experiments_data/exp_20261227_131425_b237cb.json) | Background check - 500 nm - sample dark - EHT 300 | 1 | 1 | 0 | 0 | 30 |
| [17:20:24](archive/2026-12-27/experiments_data/exp_20261227_172024_66ce59.json) | PL 12/27/2026, 5:20:24 PM | 1 | 0 | 1 | 0 | 8,000 |
| [18:30:11](archive/2026-12-27/experiments_data/exp_20261227_183011_629a33.json) | test trial 1 | 1 | 0 | 0 | 1 | 3,514 |
| [18:40:29](archive/2026-12-27/experiments_data/exp_20261227_184029_fb5713.json) | Spectrum 12/27/2026, 6:40:29 PM | 1 | 0 | 0 | 1 | 2,138 |
| [18:46:58](archive/2026-12-27/experiments_data/exp_20261227_184658_efb96a.json) | RAJ | 3 | 1 | 2 | 0 | 138 |
| [19:07:17](archive/2026-12-27/experiments_data/exp_20261227_190717_ec416a.json) | Spectrum 12/27/2026, 7:07:17 PM | 2 | 0 | 1 | 1 | 5,628 |

### Supporting evidence and tools

| Record | Source |
|---|---|
| Early kinetic numeric exports | [13:06 CSV](archive/2026-12-27/experiments_data/exp_20261227_130633_9e0c35.csv) · [13:14 CSV](archive/2026-12-27/experiments_data/exp_20261227_131425_b237cb.csv) |
| Initial D₂ exploratory series | [Raw points](d2_checks/20261227_132402/spectrum.csv) · [Late replies](d2_checks/20261227_132402/tail.csv) · [Post-scan queries](d2_checks/20261227_132402/after_scan.json) |
| Main wide series | [Serial log](d2_checks/20261227_133933/serial.csv) · [Spectrum](d2_checks/20261227_133933/spectrum.csv) · [Plot](d2_checks/20261227_133933/spectrum.html) |
| High-gain comparison | [Spectrum](d2_checks/20261227_140052_eht600/spectrum.csv) · [Comparison](d2_checks/20261227_140052_eht600/comparison.csv) · [Plot](d2_checks/20261227_140052_eht600/comparison.html) |
| BaSO₄ reference | [Retained CSV](d2_checks/reference_comparison/reference_240_800.csv) · [Embedded input](motras_experiment_gui/d2_reference.json) · [Comparison report](d2_checks/reference_comparison/D2_comparison.html) |
| Historical direct-capture code | [Initial](capture_d2.py) · [Wide](capture_d2_2000_10000.py) · [Gain comparison](capture_eht600.py) · [Tail listener](listen_d2_tail.py) |

Historical capture scripts can interact with hardware. They are linked for inspection and reproducibility of the record. Do not run them as offline examples.

### Reproduce the two apparent widths without connecting hardware

This small analysis reads the archived CSV and coefficient file only. It uses each local maximum and the first half-height crossings on either side. Run from the project directory using Python 3. No serial library is imported.

```python
import csv
import json
from pathlib import Path
from statistics import median

root = Path("d2_checks")
fit = json.loads((root / "reference_comparison/summary.json").read_text())
slope, intercept = fit["fit"]
with (root / "20261227_133933/spectrum.csv").open(newline="") as stream:
    signal = {int(row["motor_position"]): int(row["raw_energy"])
              for row in csv.DictReader(stream)}

for center in (5192, 6858):
    local = range(center - 45, center + 46)
    base = median(signal[s] for s in local if abs(s - center) >= 25)
    peak = max(range(center - 12, center + 13), key=signal.get)
    half = (signal[peak] + base) / 2

    def crossing(direction):
        for n in range(1, 46):
            a = peak + (n - 1) * direction
            b = a + direction
            if signal[a] > half >= signal[b]:
                return a + (half - signal[a]) * (b - a) / (signal[b] - signal[a])
        raise ValueError("Half-height crossing absent in local window")

    width = abs(slope) * (crossing(1) - crossing(-1))
    print(center, round(width, 3), "nm")
```

Expected output for the archived data is **1.762 nm** and **1.495 nm**. These values are tied to the specified baseline and local windows.

---

**Handover decision.** The corrected command sequence and raw data pipeline are documented and testable. Preserve the raw steps. The next evidence needed for a quantitative instrument claim is a repeatable known-line scan, an independent wavelength check and a measured line width under recorded conditions. Keep the failed runs with the successful ones. They explain why the software now distinguishes a received command, a completed motion sequence and an optical measurement.
