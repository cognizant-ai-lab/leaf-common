from leaf_common.utils.hocon_parser.resolution.hocon_resolution_error import HoconResolutionError


class ResolutionCycleError(HoconResolutionError):
    """Identify substitution cycles separately so optional references can omit cyclic values."""
