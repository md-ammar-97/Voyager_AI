class DeliveryError(Exception):
    """Raised for non-retryable delivery failures."""
    hard_bounce: bool = False
