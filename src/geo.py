"""Geography phases: NJ/NY first, then nearby Northeast states."""
from __future__ import annotations


def active_locations(config: dict) -> list[str]:
    """Full location names for the active geo phase."""
    icp = config.get("icp", {})
    phase = str(icp.get("geo_phase", "primary")).strip().lower()
    primary = icp.get("locations_primary") or ["New Jersey", "New York"]
    expand = icp.get("locations_expand") or [
        "Pennsylvania",
        "Connecticut",
        "Massachusetts",
    ]
    if phase in {"expand", "expanded", "nearby", "all"}:
        # Primary first, then nearby — preserve order, unique
        seen: set[str] = set()
        out: list[str] = []
        for loc in list(primary) + list(expand):
            if loc not in seen:
                seen.add(loc)
                out.append(loc)
        return out
    return list(primary)


def active_state_abbrevs(config: dict) -> list[str]:
    """State abbreviations matching the active geo phase."""
    icp = config.get("icp", {})
    phase = str(icp.get("geo_phase", "primary")).strip().lower()
    primary = icp.get("states_primary") or ["NJ", "NY"]
    expand = icp.get("states_expand") or ["PA", "CT", "MA"]
    if phase in {"expand", "expanded", "nearby", "all"}:
        seen: set[str] = set()
        out: list[str] = []
        for st in list(primary) + list(expand):
            key = st.upper()
            if key not in seen:
                seen.add(key)
                out.append(key)
        return out
    return [s.upper() for s in primary]


def location_blob_matches(text: str, config: dict) -> bool:
    """True if text mentions an in-scope state for the active phase."""
    blob = (text or "").lower()
    names = [x.lower() for x in active_locations(config)]
    abbrevs = [x.lower() for x in active_state_abbrevs(config)]
    if any(n in blob for n in names):
        return True
    for a in abbrevs:
        if f" {a} " in f" {blob} " or f", {a}" in blob or f" {a}." in blob:
            return True
    return False
