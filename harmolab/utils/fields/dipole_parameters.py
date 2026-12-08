"""
    This module implements the computation of electromagnetic fields and associated properties
    from triangle, edge, and current data for an antenna.

    Main functionalities:
        1. The RWG currents as current elements at the Dunavant points of every triangle
           (the radiation integral of the currents, computed by quadrature).
        2. Determination of radiated and scattered electric (E) and magnetic (H) fields at an observation point.
        3. Calculation of power density (Poynting vector), radiation density, and radiation intensity.

    Main inputs:
        * points_data, triangles_data, edges_data: the rwg1/rwg2 mesh objects.
        * current_data: Array of electric currents associated with the mesh edges.
        * observation_point: Point in space where the fields will be computed (3D vector).
        * eta: Characteristic impedance of the medium.
        * complex_k: Complex wavenumber of the medium.
"""
import numpy as np

from harmolab.utils.fields.point_field import radiated_scattered_field_at_a_point


# Degree of the Dunavant rule of compute_quadrature_dipoles: 5 (7 points per
# triangle). On strips with k d up to 0.75 (d: distance of the two centres of
# an edge, lambda/8 cells) the far field is within 1e-6 of U_max of the
# degree-11 rule, and P_rad no longer changes with the degree; degree 3 leaves
# 4e-4, degree 1 (one point per triangle) 1.6e-2, and the former model of
# Makarov's code (one dipole per edge, at the middle of its two triangle
# centres) 1.2e-1.
DEFAULT_QUADRATURE_ORDER = 5


def compute_quadrature_dipoles(points_data, triangles_data, edges_data, current_data,
                               order=DEFAULT_QUADRATURE_ORDER):
    """
    The RWG currents as current elements at the Dunavant points of every triangle.

    The field of a surface current is the integral of J(r') times a kernel over
    the surface. It is computed by the Dunavant rule of degree `order` on every
    triangle T:

        int_T J(r') K(r') dS' ~ sum_q (w_q A_T J(r_q)) K(r_q),

    i.e. a current element of moment w_q A_T J(r_q) at each point r_q, whose
    field is the full field of a dipole (compute_e_h_field). J is linear on T;
    the error comes from the kernel only: O((k h)^(order+1)) far from the
    antenna, h the size of a triangle, and O((h / D)^(order+1)) at a distance D
    of the surface comparable to h, where the result is no longer reliable.
    The sum of the moments on the two triangles of edge n is l_n I_n
    (c_n- - c_n+), the moment of its basis function (every rule integrates J
    exactly). Makarov's code put that single dipole at the middle of c_n+ and
    c_n-, freezing the phase over the basis function: P_rad came out too large
    by O((k d)^2), d = |c_n- - c_n+| (+1 % at k d = 0.33, +6 % at k d = 0.75).

    J on T+ of edge n: I_n l_n / (2 A+) (r - v+); on T-: I_n l_n / (2 A-)
    (v- - r), with v+- the vertex of T+- opposite the edge, 3 c+- minus the
    two ends of the edge.

    Parameters:
        * points_data: Points (.points, 3 x P)
        * triangles_data: Triangles (.triangles, .triangles_area, .triangles_center,
          .triangles_plus, .triangles_minus)
        * edges_data: Edges (.first_points, .second_points, .edges_length)
        * current_data: 1D complex array of the edge currents (N,)
        * order: degree of the Dunavant rule (harmolab.utils.quadrature.gauss_dunavant)

    Returns:
        * dipole_center: np.ndarray (3, T * Q), the quadrature points
        * dipole_moment: np.ndarray (3, T * Q), complex moments w_q A_T J(r_q) (A m)
    """
    from harmolab.utils.quadrature.gauss_dunavant import dunavant_rule

    xi, weights = dunavant_rule(order)
    weights = 2.0 * weights                               # sum to 1 on any triangle
    points = np.asarray(points_data.points, dtype=float)
    vertices = np.asarray(triangles_data.triangles)[:3].astype(int)
    area = np.asarray(triangles_data.triangles_area, dtype=float)
    center = np.asarray(triangles_data.triangles_center, dtype=float)
    plus = np.asarray(triangles_data.triangles_plus).astype(int)
    minus = np.asarray(triangles_data.triangles_minus).astype(int)
    length = np.asarray(edges_data.edges_length, dtype=float)
    ends = (points[:, np.asarray(edges_data.first_points).astype(int)]
            + points[:, np.asarray(edges_data.second_points).astype(int)])
    current = np.asarray(current_data, dtype=complex).ravel()

    nodes = np.einsum("qa,xat->xtq", xi, points[:, vertices])          # (3, T, Q)
    free_plus = 3.0 * center[:, plus] - ends                           # (3, N)
    free_minus = 3.0 * center[:, minus] - ends
    density = np.zeros(nodes.shape, dtype=complex)                     # J at the nodes
    scale_plus = current * length / (2.0 * area[plus])                 # (N,)
    scale_minus = current * length / (2.0 * area[minus])
    np.add.at(density, (slice(None), plus),
              scale_plus[None, :, None] * (nodes[:, plus, :] - free_plus[:, :, None]))
    np.add.at(density, (slice(None), minus),
              scale_minus[None, :, None] * (free_minus[:, :, None] - nodes[:, minus, :]))
    moment = density * (area[:, None] * weights[None, :])[None]        # (3, T, Q)
    return nodes.reshape(3, -1), moment.reshape(3, -1)


def compute_e_h_field(observation_point, eta, complex_k, dipole_moment, dipole_center):
    """
        Computes the radiated and scattered electric and magnetic fields at the observation point,
        along with associated quantities like the Poynting vector and radiation intensity.

        Parameters:
            * observation_point : Coordinates of the observation point (3D vector).
            * eta : Characteristic impedance of the medium.
            * complex_k : Complex wavenumber.
            * dipole_moment : Dipole moments associated with the edges (3xN matrix).
            * dipole_center : Dipole centers associated with the edges (3xN matrix).

        Returns:
         * e_field_total : Total electric field at the observation point (3D vector).
         * h_field_total : Total magnetic field at the observation point (3D vector).
         * poynting_vector : Poynting vector representing the transported power density (3D vector).
         * w : Radiation density (power per unit surface).
         * u : Radiation intensity (power per unit solid angle).
         * norm_observation_point : Distance between the observation point and the origin.
    """
    # Compute E and H fields at the observation point from the dipole moments
    e_field, h_field = radiated_scattered_field_at_a_point(observation_point, eta, complex_k, dipole_moment, dipole_center)

    # Sum the contributions of the dipoles to get the total fields
    e_field_total = np.sum(e_field, axis=1)
    h_field_total = np.sum(h_field, axis=1)

    # Compute the Poynting vector (power density carried by the EM waves)
    poynting_vector = 0.5 * np.real((np.cross(e_field_total.flatten(), np.conj(h_field_total).flatten())))

    # Norm of the observation point position
    norm_observation_point = np.linalg.norm(observation_point)

    # Radiation density: norm of the Poynting vector
    w = np.linalg.norm(poynting_vector)

    # Radiation intensity: radiation density scaled by the square of the distance
    u = (norm_observation_point ** 2) * w

    return e_field_total, h_field_total, poynting_vector, w, u, norm_observation_point

def compute_spherical_e_field(observation_point, norm_observation_point, e_field_total):
    """
    Calculate the spherical components (E_theta, E_phi) of the electric field
    at a specific observation point.

    This function takes the total Cartesian electric field and applies a coordinate
    transformation to project it onto the spherical basis vectors at the given
    observation point.

    Parameters
    ----------
    observation_point : array_like
        Cartesian coordinates (x, y, z) of the observation point (3-element vector).
    norm_observation_point : float
        Euclidean distance from the origin to the observation point (r).
    e_field_total : array_like
        Total electric field vector in Cartesian coordinates (E_x, E_y, E_z).

    Returns
    -------
    e_theta : complex
        Electric field component in the theta direction (complex number).
    e_phi : complex
        Electric field component in the phi direction (complex number).

    Notes
    -----
    The spherical angles are computed as:
        theta = arccos(z / r) for r > 0, and 0 for r = 0
        phi = arctan2(y, x)
    """
    # Step 1: Extract Cartesian coordinates from the observation point
    x, y, z = observation_point[0], observation_point[1], observation_point[2]
    r = norm_observation_point

    # Step 2: Compute the spherical angles (theta and phi)
    # Prevent division by zero if the point is exactly at the origin
    theta = np.arccos(z / r) if r != 0 else 0.0
    phi = np.arctan2(y, x)

    # Step 3: Extract Cartesian components of the complex Electric field
    E_x, E_y, E_z = e_field_total[0], e_field_total[1], e_field_total[2]

    # Step 4: Project the Cartesian E-field onto the Spherical unit vectors
    # Formula for E_theta
    e_theta = (E_x * np.cos(theta) * np.cos(phi) + 
               E_y * np.cos(theta) * np.sin(phi) - 
               E_z * np.sin(theta))
               
    # Formula for E_phi
    e_phi = (-E_x * np.sin(phi) + 
              E_y * np.cos(phi))

    return e_theta, e_phi

def compute_circular_components(e_theta, e_phi):
    """
    Calculate RHCP and LHCP components from spherical electric field phasors.
    
    This implementation follows the IEEE/Balanis convention based on a 
    positive time-harmonic dependency exp(+jwt). In this convention, 
    looking in the direction of propagation (away from the antenna):
    - RHCP: The electric field vector rotates clockwise.
    - LHCP: The electric field vector rotates counter-clockwise.

    Parameters
    ----------
    e_theta : complex
        Complex phasor of the electric field in the theta (polaire) direction.
    e_phi : complex
        Complex phasor of the electric field in the phi (azimuthal) direction.
    
    Returns
    -------
    rhcp : complex
        Right-Hand Circular Polarization component: (E_theta + j*E_phi) / sqrt(2).
    lhcp : complex
        Left-Hand Circular Polarization component: (E_theta - j*E_phi) / sqrt(2).
        
    Notes
    -----
    For |E_theta| = |E_phi|, the phase difference
    delta_phi = phase(E_phi) - phase(E_theta) determines the polarization:

    - delta_phi = -90 deg (E_phi = -j E_theta): the wave is purely RHCP
      (lhcp = 0).
    - delta_phi = +90 deg (E_phi = +j E_theta): the wave is purely LHCP
      (rhcp = 0).

    Check: at theta = 0 (theta_hat = x, phi_hat = y, propagation along +z),
    E = x - j y gives the real field x cos(wt) + y sin(wt), which rotates
    from x to y, i.e. clockwise for an observer looking along +z: RHCP.
    """
    # Constant for normalization
    inv_sqrt2 = 1.0 / np.sqrt(2)
    
    # According to Balanis (IEEE), RHCP uses (+j) and LHCP uses (-j)
    # for the transverse field components projection.
    rhcp = inv_sqrt2 * (e_theta + 1j * e_phi)
    lhcp = inv_sqrt2 * (e_theta - 1j * e_phi)
    
    return rhcp, lhcp