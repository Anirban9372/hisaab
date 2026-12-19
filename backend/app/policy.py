def meals_excess(meals_paise: int, people: int, cap_per_head_paise: int) -> int:
    """Paise above the per-head meals cap. Never negative."""
    # Total allowed meal spend is headcount * per-head cap; anything over is excess.
    cap_total = people * cap_per_head_paise
    return max(0, meals_paise - cap_total)
