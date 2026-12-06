"""Resolve AP hint records to this slot's own enabled physical locations."""


def hint_locations(hints, slot, enabled):
    """Accept structured server hints, never infer hints from location scouts."""
    result=set()
    if not isinstance(hints,(list,tuple)):return result
    for hint in hints:
        if isinstance(hint,(list,tuple)) and len(hint)>=5:
            hint=dict(zip(('receiving_player','finding_player','location','item','found'),hint))
        if not isinstance(hint,dict):continue
        player,location=hint.get('finding_player'),hint.get('location')
        if type(player) is int and type(location) is int and player==slot and location in enabled:
            result.add(location)
    return result
