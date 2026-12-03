"""Places in the tests: the rectangle a coordinate literal spells."""

from ontodag import dimensions as _dims


def square(literal: str) -> str:
    """The parameter of the `geo` term `literal` spells, in ontodag's
    canonical bounds: `square('41.90,12.50±5km')` is
    `41.855033..41.944967,12.439544..12.560456`."""
    return _dims.split_term(_dims.canonicalize(f"geo({literal})", _dims.KIND_RECT))[1]
