"""Indian city-wise basic wind speed (IS 875 Pt 3:2015) & seismic zone (IS 1893:2016) lookup."""

from __future__ import annotations

from pydantic import BaseModel


class IndianCityClimate(BaseModel):
    city: str
    state: str
    vb_mps: float
    seismic_zone: str  # "II" | "III" | "IV" | "V"
    notes: str = ""


INDIA_CITIES: list[IndianCityClimate] = [
    IndianCityClimate(city="Noida", state="Uttar Pradesh", vb_mps=47.0, seismic_zone="IV"),
    IndianCityClimate(city="New Delhi", state="Delhi", vb_mps=47.0, seismic_zone="IV"),
    IndianCityClimate(city="Gurugram", state="Haryana", vb_mps=47.0, seismic_zone="IV"),
    IndianCityClimate(city="Mumbai", state="Maharashtra", vb_mps=44.0, seismic_zone="III", notes="Coastal exposure check"),
    IndianCityClimate(city="Pune", state="Maharashtra", vb_mps=39.0, seismic_zone="III"),
    IndianCityClimate(city="Nagpur", state="Maharashtra", vb_mps=44.0, seismic_zone="II"),
    IndianCityClimate(city="Ahmedabad", state="Gujarat", vb_mps=39.0, seismic_zone="III"),
    IndianCityClimate(city="Surat", state="Gujarat", vb_mps=44.0, seismic_zone="III"),
    IndianCityClimate(city="Vadodara", state="Gujarat", vb_mps=44.0, seismic_zone="III"),
    IndianCityClimate(city="Chennai", state="Tamil Nadu", vb_mps=50.0, seismic_zone="III", notes="Cyclone importance factor k4"),
    IndianCityClimate(city="Coimbatore", state="Tamil Nadu", vb_mps=39.0, seismic_zone="III"),
    IndianCityClimate(city="Bengaluru", state="Karnataka", vb_mps=33.0, seismic_zone="II"),
    IndianCityClimate(city="Hyderabad", state="Telangana", vb_mps=44.0, seismic_zone="II"),
    IndianCityClimate(city="Visakhapatnam", state="Andhra Pradesh", vb_mps=50.0, seismic_zone="II", notes="Cyclone zone"),
    IndianCityClimate(city="Kochi", state="Kerala", vb_mps=39.0, seismic_zone="III"),
    IndianCityClimate(city="Kolkata", state="West Bengal", vb_mps=50.0, seismic_zone="III", notes="Cyclone importance factor k4"),
    IndianCityClimate(city="Bhubaneswar", state="Odisha", vb_mps=50.0, seismic_zone="III", notes="Cyclone zone"),
    IndianCityClimate(city="Jaipur", state="Rajasthan", vb_mps=47.0, seismic_zone="II"),
    IndianCityClimate(city="Lucknow", state="Uttar Pradesh", vb_mps=47.0, seismic_zone="III"),
    IndianCityClimate(city="Indore", state="Madhya Pradesh", vb_mps=39.0, seismic_zone="III"),
    IndianCityClimate(city="Bhopal", state="Madhya Pradesh", vb_mps=39.0, seismic_zone="II"),
    IndianCityClimate(city="Chandigarh", state="Chandigarh", vb_mps=47.0, seismic_zone="IV"),
    IndianCityClimate(city="Guwahati", state="Assam", vb_mps=50.0, seismic_zone="V", notes="Highest seismic zone V"),
    IndianCityClimate(city="Raipur", state="Chhattisgarh", vb_mps=39.0, seismic_zone="II"),
]
