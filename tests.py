from compiler import Compiler
import os

any_failed = False
for file in os.listdir('tests'):
    if not file.endswith('.py'):
        continue

    path = os.path.join('tests', file)
    src = open(path).read()

    compiled = Compiler(file).compile(src)

    try:
        result = exec(compiled)
    except AssertionError:
        print(f'Test failed: {file}')
        any_failed = True

if not any_failed:
    print('All tests pass.')
