# Far field

*[Contents](index.md) · [Version française](../fr/far_field.md)*

Far from the antenna, the field it radiates depends only on the direction: θ measured from
the +z axis, φ in the xy plane from +x towards +y (the IEEE and CST angles).

## The quantities

| Quantity | Definition | Reads as |
|----------|------------|----------|
| Directivity D | 4π U / P_rad | how the radiated power is concentrated in a direction, compared with an isotropic source |
| Gain G | 4π U / P_in | the same, counting the losses of the antenna (G = D for a perfect conductor) |
| Realized gain | 4π U / P_available | the same, also counting the mismatch with Z0 (what a measurement gives) |

U is the radiated power per unit solid angle. In dBi: 0 dBi is the isotropic source, a
half-wave dipole gives about 2.15 dBi.

## The two results

- **Far-field pattern (3D)**: a surface whose distance from the centre and colour give the
  quantity in each direction; total, θ, φ, RHCP or LHCP component.
- **Far-field cuts (polar)**: the principal cuts φ = 0°, φ = 90° and θ = 90°, as CST's
  1-D plots. The figure gives the main lobe of each cut, its direction and −3 dB width;
  the **angle guide** sketches the axes and the plane of each cut, in the colour of its
  curve.

*Properties* gives P_rad, P_in, P_rad / P_in (100 % for a perfect conductor), the
maximum directivity and gain and their direction.
