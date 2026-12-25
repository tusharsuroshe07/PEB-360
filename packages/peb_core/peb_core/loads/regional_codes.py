"""Country-specific wind/seismic presets (NSCP 2015, BNBC 2020) & EC3 National Annex factors.

Values are preliminary lookup tables for rapid site setup; verify final project
parameters against the latest official national code edition & local authority maps.
"""

from __future__ import annotations

from pydantic import BaseModel


class RegionalCityClimate(BaseModel):
    code: str
    city: str
    region: str
    vb_mps: float
    seismic_zone: str
    zone_factor_z: float
    notes: str


class EC3NationalAnnex(BaseModel):
    id: str
    label: str
    gamma_m0: float
    gamma_m1: float
    gamma_m2: float
    reference: str


# NSCP 2015 Vol. 1 Fig. 207-1 (Ultimate basic wind speed V converted from kph to m/s)
# and Sec. 208.4.4.1 (Zone 4: Z=0.40 most of PH, Zone 2: Z=0.20 Palawan/Sulu).
NSCP_CITIES: list[RegionalCityClimate] = [
    RegionalCityClimate(code="NSCP", city="Manila", region="NCR", vb_mps=75.0, seismic_zone="4", zone_factor_z=0.40, notes="270 kph V_ult (Risk Cat II), Zone 4"),
    RegionalCityClimate(code="NSCP", city="Cebu City", region="Central Visayas", vb_mps=72.2, seismic_zone="4", zone_factor_z=0.40, notes="260 kph V_ult, Zone 4"),
    RegionalCityClimate(code="NSCP", city="Davao City", region="Mindanao", vb_mps=45.8, seismic_zone="4", zone_factor_z=0.40, notes="165 kph V_ult, Zone 4"),
    RegionalCityClimate(code="NSCP", city="Clark / Pampanga", region="Central Luzon", vb_mps=69.4, seismic_zone="4", zone_factor_z=0.40, notes="250 kph V_ult, Zone 4"),
    RegionalCityClimate(code="NSCP", city="Tacloban", region="Eastern Visayas", vb_mps=86.1, seismic_zone="4", zone_factor_z=0.40, notes="310 kph V_ult (typhoon corridor), Zone 4"),
    RegionalCityClimate(code="NSCP", city="Baguio", region="CAR", vb_mps=69.4, seismic_zone="4", zone_factor_z=0.40, notes="250 kph V_ult (check topographic k_zt), Zone 4"),
    RegionalCityClimate(code="NSCP", city="Cagayan de Oro", region="Northern Mindanao", vb_mps=54.2, seismic_zone="4", zone_factor_z=0.40, notes="195 kph V_ult, Zone 4"),
    RegionalCityClimate(code="NSCP", city="Puerto Princesa", region="Palawan", vb_mps=55.6, seismic_zone="2", zone_factor_z=0.20, notes="200 kph V_ult, Zone 2"),
]

# BNBC 2020 Part 6 Table 6.2.8 (basic wind speed, 3-s gust, m/s)
# and Table 6.2.15 (seismic zone coefficient Z).
BNBC_CITIES: list[RegionalCityClimate] = [
    RegionalCityClimate(code="BNBC", city="Dhaka", region="Central", vb_mps=65.7, seismic_zone="2", zone_factor_z=0.20, notes="BNBC 2020 Table 6.2.8, Zone 2 (Moderate)"),
    RegionalCityClimate(code="BNBC", city="Chattogram", region="Southeast", vb_mps=80.0, seismic_zone="3", zone_factor_z=0.28, notes="Coastal cyclone belt, Zone 3 (Severe)"),
    RegionalCityClimate(code="BNBC", city="Sylhet", region="Northeast", vb_mps=61.1, seismic_zone="4", zone_factor_z=0.36, notes="Zone 4 (Very Severe seismic)"),
    RegionalCityClimate(code="BNBC", city="Rajshahi", region="Northwest", vb_mps=55.9, seismic_zone="2", zone_factor_z=0.20, notes="Inland low-wind, Zone 2"),
    RegionalCityClimate(code="BNBC", city="Khulna", region="Southwest", vb_mps=73.8, seismic_zone="1", zone_factor_z=0.12, notes="Zone 1 (Low seismic), high coastal wind"),
    RegionalCityClimate(code="BNBC", city="Barishal", region="South", vb_mps=78.7, seismic_zone="1", zone_factor_z=0.12, notes="Coastal cyclone wind, Zone 1"),
    RegionalCityClimate(code="BNBC", city="Rangpur", region="North", vb_mps=65.3, seismic_zone="3", zone_factor_z=0.28, notes="Zone 3 (Severe seismic)"),
    RegionalCityClimate(code="BNBC", city="Cox's Bazar", region="Southeast", vb_mps=80.0, seismic_zone="3", zone_factor_z=0.28, notes="Extreme coastal wind, Zone 3"),
]

# EN 1993-1-1 National Annex partial safety factors
EC3_NATIONAL_ANNEXES: dict[str, EC3NationalAnnex] = {
    "EU": EC3NationalAnnex(
        id="EU",
        label="EU Recommended (EN 1993-1-1)",
        gamma_m0=1.00,
        gamma_m1=1.00,
        gamma_m2=1.25,
        reference="EN 1993-1-1:2005 Recommended",
    ),
    "UK": EC3NationalAnnex(
        id="UK",
        label="UK (BS EN 1993-1-1 NA)",
        gamma_m0=1.00,
        gamma_m1=1.00,
        gamma_m2=1.10,
        reference="BS EN 1993-1-1 UK NA (γM2=1.10)",
    ),
    "DE": EC3NationalAnnex(
        id="DE",
        label="Germany (DIN EN 1993-1-1 NA)",
        gamma_m0=1.00,
        gamma_m1=1.10,
        gamma_m2=1.25,
        reference="DIN EN 1993-1-1/NA (γM1=1.10)",
    ),
}


def get_ec3_annex(annex_id: str | None) -> EC3NationalAnnex:
    key = (annex_id or "EU").upper()
    return EC3_NATIONAL_ANNEXES.get(key, EC3_NATIONAL_ANNEXES["EU"])


def get_regional_city(code: str, city_name: str | None) -> RegionalCityClimate | None:
    if not city_name:
        return None
    target = city_name.strip().lower()
    pool = NSCP_CITIES if code.upper() == "NSCP" else BNBC_CITIES if code.upper() == "BNBC" else []
    for row in pool:
        if row.city.lower() == target:
            return row
    return None
