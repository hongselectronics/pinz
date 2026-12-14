# Instruments

*Measure > Instruments* connects to a VNA over its SCPI socket, previews sweeps
on the plot, and saves named, checked files into the Data tab.

| Instrument | Connection | Notes |
|---|---|---|
| Copper Mountain S5085 | S2VNA, TCP port 5025 (enable the socket server in S2VNA) | corrected data via `CALC1:DATA:SDAT?`; single sweep with `TRIG:SOUR BUS`, `TRIG:SING`, `*OPC?` |
| LibreVNA | LibreVNA-GUI, TCP port 19542 | `:VNA:ACQ:SINGLE`, polls `:VNA:ACQ:FIN?`, reads `:VNA:TRACE:DATA? S11` |
| Simulator | none | the project's model plus noise at the placeholder σ, for trying the workflow without hardware |
| Joulescope JS220 | USB, `pip install "pinz[joulescope]"` | mean current over N seconds, saved in each sweep's metadata |

## Rules the code follows

- **pinz never switches the DC supply.** You set V_DD on the ADP5470 and type it into the
  dialog; it goes into the file name.
- **pinz does not change VNA settings after calibration.** Before every
  acquisition it reads the start and stop frequency, number of points, IF bandwidth and sweep type, and
  refuses to save if they differ from the project's. *Apply project sweep settings*
  exists for setting up **before** calibration and asks for confirmation.
- Each sweep is saved as `<name>.s1p` plus `<name>.json` (instrument ID,
  settings, V_DD, state, I_DDQ, calibration ID, temperature, notes, provenance).

!!! warning "Not yet tested on hardware"
    The S5085 and LibreVNA drivers follow the vendors' programming manuals and
    pass tests against scripted fake servers (KAT-24, KAT-25), but they have not
    been run against the real instruments. Check the first files against the
    instrument's own export before relying on them. The JS220 reader is untested.
