"""Text normalisation and US-state reference data used by the loader and geocoder."""

from __future__ import annotations

import re

US_STATES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
}  # fmt: skip

CANADIAN_PROVINCES: dict[str, str] = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "NT": "Northwest Territories",
    "NU": "Nunavut", "ON": "Ontario", "PE": "Prince Edward Island", "QC": "Quebec",
    "SK": "Saskatchewan", "YT": "Yukon",
}  # fmt: skip

STATE_NAME_TO_CODE: dict[str, str] = {name.upper(): code for code, name in US_STATES.items()}
PROVINCE_NAME_TO_CODE: dict[str, str] = {name.upper(): code for code, name in CANADIAN_PROVINCES.items()}

# Abbreviations expanded so "St. Louis" == "Saint Louis" and "Ft Worth" == "Fort Worth".
_ABBREVIATIONS = {
    "ST": "SAINT", "STE": "SAINTE", "FT": "FORT", "MT": "MOUNT", "PT": "POINT",
    "N": "NORTH", "S": "SOUTH", "E": "EAST", "W": "WEST", "SPGS": "SPRINGS", "HTS": "HEIGHTS",
}  # fmt: skip
_NON_ALNUM = re.compile(r"[^A-Z0-9 ]+")
_WS = re.compile(r"\s+")


def clean_text(value: str | None) -> str:
    """Trim and collapse internal whitespace (the CSV pads cities with spaces)."""
    return _WS.sub(" ", (value or "").strip())


def normalize_place_name(name: str) -> str:
    """Canonical key for a place name: upper-case, no punctuation, abbreviations expanded."""
    text = _NON_ALNUM.sub(" ", name.upper().replace("'", "").replace("\u2019", ""))
    return " ".join(_ABBREVIATIONS.get(token, token) for token in text.split())


def normalize_state(value: str) -> str:
    """Return a two-letter code for a US state/province code or full name, else upper-cased input."""
    text = clean_text(value).upper().rstrip(".")
    if text in US_STATES or text in CANADIAN_PROVINCES:
        return text
    return STATE_NAME_TO_CODE.get(text) or PROVINCE_NAME_TO_CODE.get(text) or text


def is_us_state(code: str) -> bool:
    """True for the 50 states plus DC."""
    return code in US_STATES
