from io import StringIO
import sys
import os

log = {}
for file in os.listdir('pocs'):
    if not file.endswith('.py'):
        continue

    path = os.path.join('pocs', file)
    src = open(path).read().split('\n',1)[1]


    env = globals().copy()

    poc = eval(src, env, env)

    code = f'({poc[-2]})'
    expect = '\n'.join([i.lstrip(' ') for i in poc[-1].strip().splitlines()])

    old = sys.stdout
    new = StringIO()
    sys.stdout = new
    exec(code, env, env)

    new.seek(0)
    output = new.read().strip()
    sys.stdout = old

    passes = output == expect

    if not passes:
        print('Failed.')
        print(f'{output=}')
        print(f'{expect=}')

    log[file] = passes

if all(log):
    print('All tests pass')
