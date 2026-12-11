class Holder:
    pass

assert isinstance(Holder, type)
assert isinstance(Holder(), Holder)
assert Holder.__name__ == "Holder"
