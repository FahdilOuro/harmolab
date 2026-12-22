# Study

*[Contents](index.md) · [Version française](../fr/study.md)*

*Simulation > Study settings…* says what to compute.

| Type | What it gives | Time |
|------|---------------|------|
| Radiation at one frequency | Z_in, S11, input power, the surface current \|J\| and the far field | one solution |
| Frequency sweep | Z_in and S11 at every frequency: \|S11\|, Z_in and the Smith chart | one solution per frequency |

For a sweep: the start and stop frequencies and the number of frequencies (both ends
included; 31 frequencies from 60 to 90 MHz give a step of 1 MHz). The unit box beside the
frequencies switches between Hz, kHz, MHz and GHz for this dialog (the default comes from
*Simulation > Units…*).

**Reference impedance Z0** (50 Ω by default): the impedance of the line or instrument the
antenna is connected to. S11 compares the antenna with it:
S11 = (Z_in − Z0) / (Z_in + Z0). Change it and S11, |S11| and the
[Smith chart](smith_chart.md) change; Z_in does not.

The hint under the fields gives the wavelength λ at the highest frequency and compares the
longest mesh edge with it (finer than λ/10 is the usual rule).

Then *Simulation > Run* (F5). The run goes on in another process: the window stays usable,
the status bar shows the progress and the time left, and *Simulation > Stop* (Shift+F5)
ends it. A result whose mesh, ports or study changed since is marked **outdated**.
