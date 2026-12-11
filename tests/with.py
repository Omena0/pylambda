class Manager:
    def __init__(self):
        self.closed = False

    def __enter__(self):
        return "resource"

    def __exit__(self, kind, value, trace):
        self.closed = True

manager = Manager()

with manager as resource:
    value = resource

assert value == "resource"
assert manager.closed
