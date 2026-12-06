"""Completed processing, rather than partial reads, defines monitor health."""
class TrackingFailure(RuntimeError):
    pass


class ProcessingHealth:
    def __init__(self, timeout=5.0):
        self.timeout = timeout
        self.failed_since = None

    def success(self):
        self.failed_since = None

    def failed(self, now, error):
        if self.failed_since is None:self.failed_since = now
        return isinstance(error, TrackingFailure) or now-self.failed_since >= self.timeout
