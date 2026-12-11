from compiler import Compiler
import os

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

