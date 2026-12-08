# Radiated fields, directivity and gain

{.mom-status}
{bdg-info}`Draft` Written from `harmolab/utils/fields/dipole_parameters.py`, `harmolab/utils/fields/point_field.py`, `harmolab/efield/efield1.py` to `efield3.py`, `harmolab/efield/far_field.py`, `harmolab/optim/farfield.py` and `harmolab/cma/modal_farfield.py` at commit `5e8d892`; rewritten for the radiation integral by quadrature at commit `fec0049`. Awaiting review.

Once the edge currents $I$ are known, every field quantity follows from them: the field at any point,
the radiated power, the pattern, the directivity, the polarisation and the radar cross section. This
page defines those quantities and says how the solver computes them: every routine integrates the
currents over the triangles with the same quadrature rule.

## The idea

The surface current $\mathbf J = \sum_n I_n\mathbf f_n$ radiates in free space. Far from the antenna
the field is a spherical wave: its amplitude decreases as $1/r$, it is transverse to the direction
$\hat{\mathbf r}$, and its dependence on the direction is the **pattern**. Integrating the power
density of that wave over a large sphere gives the radiated power; comparing the power in one
direction with the average gives the directivity; comparing it with the power taken from the
generator gives the gain.

## The far field of the currents

With the time convention $e^{j\omega t}$ and the Green's function $e^{-jkR}/(4\pi R)$ of
{doc}`efie`, the field of the currents at a distance $r$ large compared with the antenna and with the
wavelength is

```{math}
:label: eq-rf-farfield
\mathbf E(r\hat{\mathbf r}) \simeq -\frac{jk\eta_0}{4\pi r}\,e^{-jkr}
\Big[\mathbf N - (\mathbf N\cdot\hat{\mathbf r})\,\hat{\mathbf r}\Big],
\qquad
\mathbf N(\hat{\mathbf r}) = \int_S \mathbf J(\mathbf r')\,e^{jk\hat{\mathbf r}\cdot\mathbf r'}\,dS' .
```

$\mathbf N$ is the **radiation vector**. With RWG functions it is a sum over the edges,
$\mathbf N = \sum_n I_n\,\mathbf n_n(\hat{\mathbf r})$, where $\mathbf n_n$ is the same integral for
$\mathbf f_n$ alone. Only its components across $\hat{\mathbf r}$, $N_\theta$ and $N_\phi$, radiate.

## Power, intensity, directivity and gain

The **radiation intensity** is the power radiated per unit solid angle (peak phasors, hence the
factor $\tfrac12$ in the power density $\tfrac12\mathrm{Re}\{\mathbf E\times\mathbf H^*\}$):

```{math}
:label: eq-rf-intensity
U(\hat{\mathbf r}) = \frac{r^2\,|\mathbf E|^2}{2\eta_0}
= \frac{k^2\eta_0}{32\pi^2}\Big(|N_\theta|^2 + |N_\phi|^2\Big),
\qquad
P_\mathrm{rad} = \oint U\,d\Omega .
```

For a perfect conductor in free space, the radiated power is also the quadratic form of the real part
of the impedance matrix {footcite:p}`harrington1971theory`:

```{math}
:label: eq-rf-prad-r
P_\mathrm{rad} = \tfrac12\,I^\mathsf{H} R\,I, \qquad R = \mathrm{Re}\,Z .
```

The standard antenna quantities are then {footcite:p}`ieee2014terms`:

```{list-table}
:header-rows: 1
:widths: 22 38 40

* - Quantity
  - Definition
  - Normalised by
* - Directivity
  - $D(\hat{\mathbf r}) = 4\pi\,U(\hat{\mathbf r})/P_\mathrm{rad}$
  - the power that leaves the antenna
* - Radiation efficiency
  - $\eta_\mathrm{rad} = P_\mathrm{rad}/P_\mathrm{in}$
  - the power accepted at the port
* - Gain
  - $G(\hat{\mathbf r}) = 4\pi\,U(\hat{\mathbf r})/P_\mathrm{in} = \eta_\mathrm{rad}\,D(\hat{\mathbf r})$
  - the power accepted at the port
* - Realised gain
  - $G_\mathrm{r} = (1 - |\Gamma|^2)\,G$
  - the power available from the generator
```

$\Gamma$ is the reflection coefficient at the port. For a lossless perfect conductor $\eta_\mathrm{rad} = 1$ and gain
and directivity are the same number; they differ only when power is dissipated in the metal
({doc}`lossy-conductors`) or in loads.

## Polarisation

In the far field $\mathbf E = E_\theta\hat{\boldsymbol\theta} + E_\phi\hat{\boldsymbol\phi}$. With
$e^{j\omega t}$, the wave is **right-hand circularly polarised** when the field rotates clockwise for an
observer looking in the direction of propagation {footcite:p}`ieee2014terms`; that is
$E_\phi = -jE_\theta$. The field splits into a right-hand and a left-hand part:

```{math}
:label: eq-rf-cp
E_\mathrm{R} = \frac{E_\theta + jE_\phi}{\sqrt 2},
\qquad
E_\mathrm{L} = \frac{E_\theta - jE_\phi}{\sqrt 2},
\qquad
\mathrm{AR} = \frac{|E_\mathrm{R}| + |E_\mathrm{L}|}{\big||E_\mathrm{R}| - |E_\mathrm{L}|\big|} .
```

A purely right-hand wave gives $E_\mathrm{L} = 0$, a linear one $|E_\mathrm{R}| = |E_\mathrm{L}|$
(infinite axial ratio AR). The partial intensities $U_\mathrm{R,L} = r^2|E_\mathrm{R,L}|^2/(2\eta_0)$
add up to $U$, and $4\pi U_\mathrm{R,L}/P_\mathrm{rad}$ are the partial directivities, in dBic.

## Radar cross section

In scattering, the field radiated by the induced currents is the scattered field $\mathbf E^s$. The
radar cross section compares the power scattered towards a direction with the power density of the
incident wave:

```{math}
:label: eq-rf-rcs
\sigma = \lim_{r\to\infty} 4\pi r^2\,\frac{|\mathbf E^s|^2}{|\mathbf E^i|^2} .
```

## In this solver

:::{admonition} Theory vs. implementation
:class: theory

Every field routine evaluates {eq}`eq-rf-farfield` through the same discretisation of the radiation
integral: the current of each triangle is replaced by current elements at the nodes of a
Gauss–Dunavant rule ({doc}`numerical-integration`). `harmolab/efield/far_field.py` takes the limit
$r\to\infty$; `efield1` to `efield3` sum the complete fields of the same elements at a finite
distance.
:::

### The current elements (`dipole_parameters.compute_quadrature_dipoles`)

On a triangle $T$ the current is linear, and the integral of $\mathbf J$ times any kernel $K$ is
computed by a Dunavant rule with nodes $\mathbf r_q$ and weights $w_q$, $\sum_q w_q = 1$:

```{math}
:label: eq-rf-elements
\int_T \mathbf J(\mathbf r')\,K(\mathbf r')\,dS' \simeq \sum_q \mathbf m_q\,K(\mathbf r_q),
\qquad
\mathbf m_q = w_q\,A_T\,\mathbf J(\mathbf r_q),
```

with $\mathbf J = \sum_n I_n\mathbf f_n$ and, from {doc}`rwg-basis-functions`,
$\mathbf f_n = \frac{\ell_n}{2A_n^+}(\mathbf r - \mathbf v_n^+)$ on $T_n^+$ and
$\mathbf f_n = \frac{\ell_n}{2A_n^-}(\mathbf v_n^- - \mathbf r)$ on $T_n^-$. Each $\mathbf m_q$ is a
current element (a small dipole, in A·m) placed at $\mathbf r_q$. The free vertex $\mathbf v_n^\pm$ is
obtained as $3\,\mathbf r_n^{c\pm}$ minus the two ends of edge $n$.

Because $\mathbf J$ is linear on each triangle, every rule integrates it exactly: whatever the degree,
the moments on the two triangles of edge $n$ add up to
$\int I_n\mathbf f_n\,dS = \ell_n I_n(\mathbf r_n^{c-} - \mathbf r_n^{c+})$. What the rule
approximates is the variation of the kernel over the triangle, here the phase
$e^{jk\hat{\mathbf r}\cdot\mathbf r'}$: the error is $O\big((kh)^{p+1}\big)$ for a rule of degree $p$
and triangles of size $h$. The default degree is 5, with 7 nodes per triangle
(`DEFAULT_QUADRATURE_ORDER`); {numref}`fig-rf-models` shows what it leaves.

:::{note}
The MATLAB code of {footcite:t}`makarov2002`, and this solver until December 2026, put one dipole per
RWG function at the middle of its two centroids:

```{math}
:label: eq-rf-dipole
\mathbf m_n = \ell_n\,I_n\left(\mathbf r_n^{c-} - \mathbf r_n^{c+}\right),
\qquad
\mathbf r_n = \tfrac12\left(\mathbf r_n^{c+} + \mathbf r_n^{c-}\right).
```

The moment is exact, but all the current of $\mathbf f_n$ radiates from the single point
$\mathbf r_n$. This overestimates the radiated power by $O\big((kd)^2\big)$,
$d = |\mathbf r_n^{c-} - \mathbf r_n^{c+}|$: by 1 % to 6 % on strips meshed with $\lambda/14$ to
$\lambda/8$ cells, and the efficiency printed by `efield2`, capped at 100 %, hid it. The model was
removed in favour of {eq}`eq-rf-elements`.
:::

### Fields at a finite distance (`efield1` to `efield3`)

`point_field.radiated_scattered_field_at_a_point` sums the **complete** fields of the current
elements (near, intermediate and far terms) at the observation point $\mathbf r$. With
$\mathbf R = \mathbf r - \mathbf r_q$, $R = |\mathbf R|$,
$C = \frac{1}{R^2}\big(1 + \frac{1}{jkR}\big)$ and
$\mathbf M = \frac{\mathbf R\cdot\mathbf m_q}{R^2}\,\mathbf R$:

```{math}
:label: eq-rf-dipole-fields
\begin{aligned}
\mathbf H_q &= \frac{jk}{4\pi}\,(\mathbf m_q\times\mathbf R)\,C\,e^{-jkR},\\
\mathbf E_q &= \frac{\eta_0}{4\pi}\Big[(\mathbf M - \mathbf m_q)\Big(\frac{jk}{R} + C\Big) + 2\,\mathbf M\,C\Big]e^{-jkR}.
\end{aligned}
```

Far away only the $jk/R$ term survives and the sum tends to {eq}`eq-rf-farfield` with
$\mathbf N = \sum_q \mathbf m_q\,e^{jk\hat{\mathbf r}\cdot\mathbf r_q}$.
`dipole_parameters.compute_e_h_field` adds the contributions of all the elements and returns
$\mathbf E$, $\mathbf H$, the time-averaged Poynting vector
$\mathbf S = \tfrac12\mathrm{Re}\{\mathbf E\times\mathbf H^*\}$, $w = |\mathbf S|$ and
$u = |\mathbf r|^2 w$. The functions of `efield1` to `efield3` take the degree of the rule as
`quadrature_order` (default 5).

**`efield1`** prints these quantities at one point and returns $\mathbf E$ and $\mathbf H$
(`calculate_electric_magnetic_field_at_point`); it also gives the $\theta$, $\phi$, RHCP and LHCP
components with the axial ratio (`analyze_point_fields_polarization`). In scattering mode it prints
the RCS, `efield1.compute_rcs`: $\sigma = 4\pi|\mathbf r|^2|\mathbf E^s|^2/|\mathbf E_0|^2$, i.e.
{eq}`eq-rf-rcs` at a finite distance, with $\mathbf E_0$ the `polarization` vector given to
`scattering_algorithm` (which uses it as is, without normalising it). The result therefore does not
depend on the amplitude chosen for the incident wave.

**`efield2`** (`radiation_intensity_distribution_over_sphere_surface`) draws the pattern on a sphere
of **radius 100 m** centred at the origin: the unit sphere of `gmsh_function.create_hollow_sphere`
(10 296 triangles), scaled by 100 in `load_or_create_hollow_sphere`. With $\mathbf c_t$ the centroid
of sphere triangle $t$, the maximum directivity is

```{math}
:label: eq-rf-efield2
D_\mathrm{max} \approx \frac{4\pi\,\max_t |\mathbf c_t|^2\,|\mathbf S(\mathbf c_t)|}{P_\mathrm{rad}},
```

with $P_\mathrm{rad}$ from `far_field.radiated_power` ({eq}`eq-rf-prad-gl` below), not from the
sphere mesh. The value is printed and saved (`gainLinear` in `path.mat_gain_power`) as **"Gain"**,
but it is normalised by $P_\mathrm{rad}$: it is the **directivity**. The 3D pattern is drawn from the
same quantity at the sphere vertices, in dB.

**The efficiency** printed by `efield2.compute_antenna_efficiency_metrics` is
$P_\mathrm{rad}/P_\mathrm{in}$, with $P_\mathrm{in} = \tfrac12\mathrm{Re}\{V^\mathsf T I^*\}$ from the
port results ({doc}`excitations`). It is not clipped: for a perfect conductor it is 1 to the accuracy
of {eq}`eq-rf-elements` (better than $10^{-6}$ with $\lambda/8$ cells), and a warning is printed above
$1 + 10^{-3}$. The case of lossy antennas is discussed in {doc}`lossy-conductors`.

**Circular polarisation.** `efield2.polar_circular_gain_distribution_over_sphere` (aliases
`display_rhcp_gain`, `display_lhcp_gain`) and `efield3.antenna_circular_directivity_pattern` compute
$4\pi U_\mathrm{R,L}/P_\mathrm{rad}$ with {eq}`eq-rf-cp` (`dipole_parameters.compute_circular_components`),
labelled "Gain (dBic)" or "Directivity (dBic)": they are partial directivities. The formulas follow
the IEEE convention: a pure RHCP wave has $\arg E_\phi - \arg E_\theta = -90°$.

**`efield3`** draws two cuts at $r$ = 100 m, normalised by the $P_\mathrm{rad}$ that `efield2` saved
(so `efield2` must run first). `antenna_directivity_pattern`: the $yz$ plane ($\phi = 90°$), against
the angle from the $+y$ axis, and the $xy$ plane ($\theta = 90°$), against $\phi$; it returns the
two cuts in dB. `antenna_circular_directivity_pattern`: the $yz$ plane ($\phi = 90°$) and the $xz$
plane ($\phi = 0°$), against the angle from the $+y$ and $+x$ axis respectively.

**Characteristic modes.** `cma.modal_farfield.compute_modal_farfield(points, triangles, edges, …)`
uses the same current elements, the same sphere and the same $P_\mathrm{rad}$ for the directivity of
one mode.

### The far field (`efield/far_field.py`)

`far_field_vectors` evaluates the limit of {eq}`eq-rf-dipole-fields` for $r\to\infty$, without an
observation sphere:

```{math}
:label: eq-rf-farfield-elements
\mathbf F(\hat{\mathbf r}) = \lim_{r\to\infty} r\,e^{jkr}\,\mathbf E
= \frac{jk\eta_0}{4\pi}\sum_q\Big[(\hat{\mathbf r}\cdot\mathbf m_q)\,\hat{\mathbf r} - \mathbf m_q\Big]
e^{jk\hat{\mathbf r}\cdot\mathbf r_q},
\qquad
U = \frac{|\mathbf F|^2}{2\eta_0}.
```

`radiated_power` integrates $U$ over the sphere. The elements are first moved by their mean position
($|\mathbf F|$ does not change); with $a$ the largest distance of an element from it,
$L = \lceil ka\rceil + 10$, the rule takes the $L+1$ Gauss–Legendre nodes $u_i$, weights $\omega_i$,
in $u = \cos\theta$ and $2L+2$ equally spaced angles $\phi_j$:

```{math}
:label: eq-rf-prad-gl
P_\mathrm{rad} \simeq \frac{2\pi}{2L+2}\sum_{i=1}^{L+1}\sum_{j=1}^{2L+2}\omega_i\,
U(\arccos u_i,\,\phi_j).
```

It is exact for polynomials of degree $2L+1$ in $u$ and for $e^{jm\phi}$, $|m|\le 2L+1$, i.e. for
$|\mathbf F|^2$ when the field is band-limited to degree $L$, as the field of currents inside a sphere
of radius $a$ is, up to a tail past $ka$ that the margin of 10 makes negligible. The poles are not
nodes, so the angular basis is never needed there.

`far_field_pattern(path)` reads a solved radiation problem and returns a `FarFieldPattern`: $F_\theta$
and $F_\phi$ on a 2° grid and on the three principal cuts at 0.5°, with $P_\mathrm{rad}$ from
{eq}`eq-rf-prad-gl`. The Qt interface computes its far-field results with it.

### The radiation operator of the reduced multiport model (`optim/farfield.py`)

`RadiationOperator(points, triangles, edges, frequency, quad_order=7)` is an independent
implementation of the same integral, written for the reduced multiport model
({doc}`reduced-multiport`): it keeps $\mathbf n_n(\hat{\mathbf r})$ of {eq}`eq-rf-farfield` edge by
edge, so that a far-field objective is a quadratic form in the port voltages. `intensity` gives
$U_\theta$ and $U_\phi$ of {eq}`eq-rf-intensity`; `radiated_power_sphere` integrates $U$ with
Gauss–Legendre nodes in $\cos\theta$ and the trapezoid rule in $\phi$, on a grid sized from $ka$. It
uses the constants $\varepsilon_0$, $\mu_0$ of `calculate_z_matrice`, so its $P_\mathrm{rad}$ can be
compared with {eq}`eq-rf-prad-r` to machine precision.

## How accurate is it? A check

The centre-fed strip of {doc}`excitations` (75 MHz, 2 m × 5 cm, gap 50 mm) was solved on five meshes.
The far field was computed with rules of degree 1 to 7 and compared with degree 11, and the radiated
power was computed from the far field and compared with {eq}`eq-rf-prad-r`.

```{figure} ../figures/generated/radiated_fields_models.svg
:name: fig-rf-models
:class: mom-generated
:width: 100%
:target: ../_images/radiated_fields_models.svg
:alt: Left, the largest difference of the far-field intensity from the degree-11 rule, relative to its maximum, against the degree of the rule, for five meshes; it falls from about 4e-4 at degree 1 to 1e-8 at degree 3 and 1e-13 at degree 5 on all but the coarsest mesh. Right, relative difference of five radiated-power estimates from one half of I^H R I against the number of triangles, on log axes: the port power stays near 1e-15, the far field of degree 5 and the radiation operator of degree 7 between 1e-14 and 3e-11, degree 3 near 5e-9 and degree 1 near 1.7e-4.

(a) Largest difference of the far-field intensity from that of the degree-11 rule, over a 2° × 4°
grid of directions, relative to its maximum, against the degree of the Dunavant rule. (b) Relative
difference of each estimate of $P_\mathrm{rad}$ from $\tfrac12 I^\mathsf H R I$: the input power of
the port, `far_field.radiated_power` with rules of degree 1, 3 and 5, and `RadiationOperator`
(degree 7).
[Generated by `documentation/figure_notebooks/theory_radiated_fields.ipynb` on solver commit `fec0049`; all values in `radiated_fields.json`. Click to enlarge.]{.mom-provenance}
```

What the figure shows:

- **Port power and $\tfrac12 I^\mathsf H R I$ agree to $10^{-15}$.** This is an algebraic identity, not
  a physical check: with $V = ZI$ and $Z$ symmetric,
  $\tfrac12\mathrm{Re}\{V^\mathsf T I^*\} = \tfrac12\mathrm{Re}\{I^\mathsf H Z I\} = \tfrac12 I^\mathsf H R I$.
  It holds because the impedance matrix is assembled symmetric (`fill_mode="full_sym"`).
- **The default rule reaches rounding error.** With degree 5 the radiated power differs from
  $\tfrac12 I^\mathsf H R I$ by $3\times10^{-11}$ on the coarsest mesh and by at most
  $2\times10^{-13}$ on the others, and the pattern by $6\times10^{-11}$ of its maximum, then
  $10^{-12}$ to $10^{-13}$. `RadiationOperator`, written separately, agrees to $10^{-13}$. Two
  independent computations, one through the Green's function in $Z$, the other through the far
  field, give the same radiated power.
- **One point per triangle is not enough.** Degree 1 leaves $1.7\times10^{-4}$ on $P_\mathrm{rad}$
  and $3.5\times10^{-4}$ on the pattern, and refining the mesh does not help: the strip has one cell
  across its width, so its triangles keep a 5 cm side ($kh \approx 0.08$) whatever the number of
  cells along it. Degree 3 leaves $5\times10^{-9}$.
- **The finite radius of `efield1` to `efield3`** is visible on a directivity cut in the plane of the
  strip axis (164 triangles): the peak is 1.65695 at 100 m and 1.65729 (2.19 dBi) for $r\to\infty$,
  and within 20 dB of the peak the two cuts differ by at most $4.5\times10^{-3}$ dB.

These errors are far below those of the impedance matrix and of the port model
({doc}`numerical-limits`). On antennas whose cells are larger compared with the wavelength the
default rule still leaves less than $10^{-6}$ ($\lambda/8$ cells), so an efficiency of a perfect
conductor that is not 1 to that accuracy points to a problem upstream (port, mesh), not to the field
computation.

## Assumptions and limits

- **Close to the surface.** The quadrature assumes that the kernel varies slowly over a triangle.
  At a distance $D$ of the surface comparable with the size $h$ of the triangles, the error becomes
  $O\big((h/D)^{p+1}\big)$: `efield1` within a few triangle sizes of the antenna is not reliable.
- **Finite radius.** `efield2` and `efield3` evaluate the complete fields at 100 m, not the limit
  $r\to\infty$ of `far_field.py`. For an antenna whose size is not small compared with 100 m, the
  observation sphere is no longer in the far field. $P_\mathrm{rad}$ does not depend on the radius.
- **Origin.** The sphere of `efield2` and the cuts of `efield3` are centred at the coordinate origin:
  the antenna should be meshed around it. `far_field.py` does not depend on the origin.
- **Naming.** "Gain" in `efield2` and "Gain (dBic)" are directivities; neither realised gain nor
  $G = \eta_\mathrm{rad}D$ with a computed $P_\mathrm{cond}$ is reported by `harmolab/efield/`.
- **RCS** is evaluated at a finite distance (the observation point given to `efield1`), not in the
  limit $r\to\infty$.

## Where to look in the code

```{list-table}
:header-rows: 1
:widths: 45 55

* - Function
  - Computes
* - `utils/fields/dipole_parameters.compute_quadrature_dipoles`
  - $\mathbf m_q$, $\mathbf r_q$ of {eq}`eq-rf-elements`
* - `utils/fields/point_field.radiated_scattered_field_at_a_point`
  - fields of every element, {eq}`eq-rf-dipole-fields`
* - `utils/fields/dipole_parameters.compute_e_h_field`
  - $\mathbf E$, $\mathbf H$, $\mathbf S$, $w$, $u$ at one point
* - `utils/fields/dipole_parameters.compute_spherical_e_field`, `compute_circular_components`
  - $E_\theta$, $E_\phi$; $E_\mathrm R$, $E_\mathrm L$ of {eq}`eq-rf-cp`
* - `efield/far_field.far_field_vectors`, `radiated_power`, `far_field_pattern`
  - $\mathbf F$ of {eq}`eq-rf-farfield-elements`, $P_\mathrm{rad}$ of {eq}`eq-rf-prad-gl`, pattern and cuts
* - `efield/efield1.calculate_electric_magnetic_field_at_point`, `analyze_point_fields_polarization`
  - fields, polarisation, axial ratio and RCS at one point
* - `efield/efield1.compute_rcs`
  - $4\pi r^2|\mathbf E^s|^2/|\mathbf E_0|^2$
* - `efield/efield2.compute_total_radiated_power`
  - $P_\mathrm{rad}$ ({eq}`eq-rf-prad-gl`) and $u$ on the sphere
* - `efield/efield2.radiation_intensity_distribution_over_sphere_surface`
  - $D_\mathrm{max}$ of {eq}`eq-rf-efield2` (printed as "Gain"), efficiency, 3D pattern
* - `efield/efield3.antenna_directivity_pattern`, `antenna_circular_directivity_pattern`
  - two pattern cuts each
* - `optim/farfield.RadiationOperator`
  - $\mathbf n_n$, $U$, $P_\mathrm{rad}$ edge by edge, for the reduced multiport model
```

## Continue

::::{grid} 1 1 3 3
:gutter: 3

:::{grid-item-card} {fas}`arrow-right` Next: characteristic modes
:link: characteristic-modes
:link-type: doc

Radiating currents of the shape alone
:::

:::{grid-item-card} {fas}`sliders` Reduced multiport model
:link: reduced-multiport
:link-type: doc

Exact power balance and far-field objectives
:::

:::{grid-item-card} {fas}`clipboard-check` Feature status
:link: ../validation/feature-status
:link-type: doc

What is validated, and how
:::
::::

## References

```{footbibliography}
```
