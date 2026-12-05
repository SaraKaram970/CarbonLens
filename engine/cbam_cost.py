"""Calculate CBAM certificates and their estimated cost."""


def certificates_per_tonne(
    emissions_per_t: float,
    benchmark: float,
    cbam_factor: float,
    markup: float = 0.0,
) -> float:
    """Return non-negative certificates per tonne.

    The DEFAULT case is verified against the CSV (60 rows). The ACTUAL case
    (markup=0, using the plant's own emissions) is our understanding only;
    verify on Reg. 2025/2547.
    """
    return max(
        emissions_per_t * (1 + markup) - benchmark * cbam_factor,
        0.0,
    )


def cost_per_tonne(certs_per_t: float, price_eur: float) -> float:
    """Return the certificate cost per tonne in euros."""
    return certs_per_t * price_eur
