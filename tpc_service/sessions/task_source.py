"""Offline hints for finding the Python that generated a failed model call."""
import ast
import hashlib
from pathlib import Path
import re


def _function(tree, generator):
    if not isinstance(generator, str) or not all(p.isidentifier() for p in generator.split('.')):
        raise ValueError('Expected a Python generator function name')
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for part in generator.split('.'):
        matches = [n for n in tree.body if isinstance(n, functions + (ast.ClassDef,)) and n.name == part]
        if len(matches) != 1:
            raise ValueError('Generator must identify one function in the source file')
        tree = matches[0]
    if not isinstance(tree, functions):
        raise ValueError('Generator must identify a function')
    return tree


def _sites(function):
    """Recognize model API calls and literal call records, including those in loops."""
    for statement in function.body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', None)
                yield name, node.lineno
                if (name in ('call', 'model_call') and node.args
                        and isinstance(node.args[0], ast.Constant)):
                    yield node.args[0].value, node.args[0].lineno
                for arg in node.keywords:
                    if arg.arg == 'method' and isinstance(arg.value, ast.Constant):
                        yield arg.value.value, arg.value.lineno
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if (isinstance(key, ast.Constant) and key.value == 'method'
                            and isinstance(value, ast.Constant)):
                        yield value.value, value.lineno


def capture_source(path, generator, plan):
    """Fingerprint one file and index candidate lines without importing it or storing text."""
    path = Path(path)
    if not path.is_absolute() or path.suffix.lower() != '.py' or not path.is_file():
        raise ValueError('Expected an existing absolute Python source path (.py)')
    raw = path.read_bytes()
    try:
        tree = ast.parse(raw)
    except (SyntaxError, UnicodeError, ValueError, RecursionError):
        # SyntaxError may include a line of source in a diagnostic.
        raise ValueError('Could not parse Python generator source') from None
    function = _function(tree, generator)
    stages = [[c['method'] for c in stage['calls']] for stage in plan['stages']]
    methods = {name: set() for stage in stages for name in stage}
    for name, line in _sites(function):
        if name in methods:
            methods[name].add(line)
    # Store one integer per generated call, independent of JSON key order.
    indices = {name: i for i, name in enumerate(sorted(methods))}
    return dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest(), generator=generator,
                line_start=function.lineno, line_end=function.end_lineno,
                methods={name: sorted(lines) for name, lines in methods.items()},
                stages=[[indices[name] for name in stage] for stage in stages])


def source_location(source, stage_index, diagnosis):
    """Match a zero-based worker call to the retained source revision, even after edits."""
    if not source:
        return {}
    result = {k: source[k] for k in ('path', 'sha256', 'generator', 'line_start', 'line_end')}
    result.update(stage_index=stage_index, call_index=None, method=None,
                  candidate_lines=[], confidence='generator_only')
    match = re.fullmatch(r'model_api\.calls\[([0-9]{1,9})\]\.(\w+)', (diagnosis or {}).get('stage') or '')
    if not match or type(stage_index) is not int or not 0 <= stage_index < len(source['stages']):
        return result
    index, method = int(match[1]), match[2]
    stage = source['stages'][stage_index]
    if index >= len(stage) or sorted(source['methods'])[stage[index]] != method:
        return result
    result.update(call_index=index, method=method)
    lines = source['methods'][method]
    if lines:
        result.update(candidate_lines=lines[:16], candidate_count=len(lines),
                      confidence='single_candidate' if len(lines) == 1 else 'multiple_candidates')
    return result
