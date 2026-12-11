try:
    result = int("3")
except ValueError:
    result = -1
else:
    result += 2
finally:
    finished = True

assert result == 5
assert finished
