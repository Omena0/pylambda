
class Holder:
    pass

holder = Holder()
holder.value = 10

values = [0, 0]
index = 1
item = 42
values[index] = item

assert holder.value == 10
assert values == [0, 42]
