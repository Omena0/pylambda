total = 0

for number in range(5):
    if number == 2:
        continue
    total += number

index = 0
while index < 3:
    index += 1

assert total == 8
assert index == 3
