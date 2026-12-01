"""
PyOptimize engine
-----------------
Runs inside Pyodide (or CPython). Pure standard library.

Pipeline:
  1. Parse user code -> AST
  2. Static complexity analysis (loop nesting, recursion / master theorem,
     halving loops, builtin costs, membership tests, etc.)
  3. Empirical benchmark of the whole program + growth benchmark of the
     "hot" function with generated inputs of increasing size; least-squares
     fit against canonical growth models.
  4. Rule-based optimizer: a sequence of AST transformations.  Every
     transformation is applied, compiled and then *verified* against the
     original using randomized differential testing.  Transformations that
     change behaviour are reverted automatically.
  5. Re-analyze + re-benchmark optimized code.
"""
import ast
import sys
import io
import time
import math
import random
import json
import copy
import traceback
import functools
import collections
import itertools
import bisect
import gc
import types

# Under Pyodide (Emscripten) the WebAssembly stack overflows *before* CPython's
# default recursion limit is reached, which kills the interpreter.  Python 3.12
# does not count C-level frames (e.g. lru_cache wrappers), so stay conservative.
SANDBOX_RECURSION_LIMIT = 240
if sys.platform == "emscripten":
    sys.setrecursionlimit(SANDBOX_RECURSION_LIMIT)

# --------------------------------------------------------------------------
# progress reporting (js_progress is injected by the worker, optional)
# --------------------------------------------------------------------------
def _progress(stage, message, payload=None):
    try:
        fn = globals().get("js_progress")
        if fn is not None:
            fn(json.dumps({"stage": stage, "message": message, "payload": payload}))
    except Exception:
        pass


# --------------------------------------------------------------------------
# Complexity algebra
# --------------------------------------------------------------------------
class Cx:
    """n^p * (log n)^l * e^n  (fact => n!)"""
    __slots__ = ("p", "l", "e", "fact")

    def __init__(self, p=0.0, l=0, e=0, fact=False):
        self.p = float(p)
        self.l = int(l)
        self.e = int(e)
        self.fact = bool(fact)

    def key(self):
        return (1 if self.fact else 0, self.e, self.p, self.l)

    def __mul__(self, other):
        e = 0
        if self.e and other.e:
            e = self.e * other.e
        else:
            e = self.e or other.e
        return Cx(self.p + other.p, self.l + other.l, e, self.fact or other.fact)

    def __or__(self, other):  # max
        return self if self.key() >= other.key() else other

    def is_const(self):
        return self.key() == (0, 0, 0.0, 0)

    def __str__(self):
        if self.fact:
            return "O(n!)"
        parts = []
        if self.e:
            parts.append(f"{self.e}^n")
        if self.p:
            if self.p == 0.5:
                parts.append("√n")
            elif self.p == 1:
                parts.append("n")
            elif self.p == 1.5:
                parts.append("n√n")
            elif float(self.p).is_integer():
                parts.append("n" + _sup(int(self.p)))
            else:
                parts.append(f"n^{self.p:g}")
        if self.l:
            parts.append("log n" if self.l == 1 else "log" + _sup(self.l) + " n")
        if not parts:
            return "O(1)"
        return "O(" + " · ".join(parts) + ")"

    def rank(self):
        """numeric rank for comparison in the UI (bigger = slower)"""
        if self.fact:
            return 100
        if self.e:
            return 50 + self.e
        return self.p * 10 + self.l


def _sup(n):
    return str(n).translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"))


C1 = Cx()
CLOG = Cx(0, 1)
CSQRT = Cx(0.5)
CN = Cx(1)
CNLOGN = Cx(1, 1)
CN2 = Cx(2)


# --------------------------------------------------------------------------
# AST helpers
# --------------------------------------------------------------------------
LIST_NAMES = {"arr", "array", "nums", "numbers", "lst", "list", "items", "values", "data",
              "elements", "seq", "sequence", "l", "xs", "ys", "vals", "vector",
              "numbers_list", "input_list", "words", "lists", "collection", "prices", "heights",
              "weights", "scores", "points", "intervals", "digits"}
INT_NAMES = {"n", "num", "number", "k", "x", "y", "m", "target", "limit", "size", "count",
             "total", "value", "v", "i", "j", "p", "q", "amount", "steps", "length", "depth",
             "max_value", "capacity", "sum_", "goal", "index", "idx", "base", "exp", "power",
             "exponent", "rows", "cols", "r", "c", "num1", "num2", "low", "high"}
STR_NAMES = {"s", "string", "text", "word", "str_", "s1", "s2", "pattern", "sentence", "txt",
             "t", "needle", "haystack", "name", "message", "line", "chars"}
MATRIX_NAMES = {"matrix", "grid", "board", "mat", "table", "graph_matrix"}
DICT_NAMES = {"d", "dct", "mapping", "dictionary", "graph", "adj", "memo", "cache", "freq",
              "counts", "hashmap", "lookup"}
SET_LIKE_CALLS = {"set", "frozenset", "dict", "Counter", "defaultdict", "OrderedDict", ".Counter", ".defaultdict", ".OrderedDict", ".fromkeys"}
MUTATING_METHODS = {"append", "extend", "insert", "pop", "remove", "sort", "reverse", "clear",
                    "update", "add", "discard", "setdefault", "popitem", "appendleft", "popleft",
                    "push", "put"}


def node_names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def names_written(node):
    """names assigned, mutated via method call, or subscript-assigned inside node"""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in targets:
                for sub in ast.walk(t):
                    if isinstance(sub, ast.Name):
                        out.add(sub.id)
        elif isinstance(n, (ast.For, ast.comprehension)):
            for sub in ast.walk(n.target):
                if isinstance(sub, ast.Name):
                    out.add(sub.id)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr in MUTATING_METHODS:
                base = n.func.value
                while isinstance(base, (ast.Subscript, ast.Attribute)):
                    base = base.value
                if isinstance(base, ast.Name):
                    out.add(base.id)
        elif isinstance(n, ast.Delete):
            for t in n.targets:
                for sub in ast.walk(t):
                    if isinstance(sub, ast.Name):
                        out.add(sub.id)
        elif isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name):
            out.add(n.target.id)
    return out


def is_const_int(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)


def is_name(node, name=None):
    return isinstance(node, ast.Name) and (name is None or node.id == name)


def call_name(node):
    """'sorted' for sorted(x);  '.sort' for x.sort()"""
    if not isinstance(node, ast.Call):
        return None
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return "." + node.func.attr
    return None


def attr_base_name(node):
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
        return node.value.id
    return None


def set_parents(tree):
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            child._parent = parent
    return tree


def iter_stmt_lists(node):
    for field in ("body", "orelse", "finalbody"):
        lst = getattr(node, field, None)
        if isinstance(lst, list):
            yield field, lst
    if isinstance(node, ast.Try):
        for h in node.handlers:
            yield "handler", h.body
    if isinstance(node, ast.Match) if hasattr(ast, "Match") else False:
        for c in node.cases:
            yield "case", c.body


def enclosing_loops(node):
    out = []
    cur = getattr(node, "_parent", None)
    while cur is not None:
        if isinstance(cur, (ast.For, ast.While)):
            out.append(cur)
        if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            break
        cur = getattr(cur, "_parent", None)
    return out  # innermost first


def dump_src(tree):
    ast.fix_missing_locations(tree)
    return ast.unparse(tree)


def contains_node_type(node, types):
    return any(isinstance(n, types) for n in ast.walk(node))


# --------------------------------------------------------------------------
# Type inference for parameters (used for benchmarks & differential testing)
# --------------------------------------------------------------------------
def _effective_fn_args(fn):
    """Parameters excluding receiver `self`/`cls` on non-static class methods."""
    args = list(fn.args.args)
    if args and args[0].arg in ("self", "cls") and isinstance(getattr(fn, "_parent", None), ast.ClassDef):
        if not any(isinstance(d, ast.Name) and d.id == "staticmethod" for d in fn.decorator_list):
            return args[1:]
    return args


def infer_param_types(fn, tree, source_calls):
    """Return list of type tags for params: int | list | str | strlist | floatlist | matrix | dict | float | set | any"""
    eff_args = _effective_fn_args(fn)
    params = [a.arg for a in eff_args]
    tags = {}
    # 1) annotations
    for a in eff_args:
        if a.annotation is not None:
            ann = ast.unparse(a.annotation).lower()
            if "list" in ann or "sequence" in ann or "iterable" in ann or "tuple" in ann:
                if ann.count("list") + ann.count("tuple") >= 2:
                    tags[a.arg] = "matrix"
                elif "str" in ann:
                    tags[a.arg] = "strlist"
                elif "float" in ann:
                    tags[a.arg] = "floatlist"
                else:
                    tags[a.arg] = "list"
            elif "int" in ann:
                tags[a.arg] = "int"
            elif "str" in ann:
                tags[a.arg] = "str"
            elif "dict" in ann or "mapping" in ann:
                tags[a.arg] = "dict"
            elif "float" in ann:
                tags[a.arg] = "float"
            elif "set" in ann:
                tags[a.arg] = "set"
    # 2) literal arguments at call sites (including simple `[c] * k` constant repeats) + doctest `>>> fn(...)`
    for call in source_calls.get(fn.name, []):
        for i, arg in enumerate(call.args):
            if i >= len(params) or params[i] in tags:
                continue
            ok_val, val = _eval_call_arg(arg)
            if not ok_val:
                continue
            tags[params[i]] = _tag_of_value(val)
    try:
        for doc_args in extract_docstring_calls(fn):
            for i, val in enumerate(doc_args):
                if i < len(params) and params[i] not in tags:
                    tags[params[i]] = _tag_of_value(val)
    except Exception:
        pass
    # 3) usage inside function body
    for p in params:
        if p in tags:
            continue
        usage = _usage_tag(fn, p)
        if usage:
            tags[p] = usage
    # 4) names
    for p in params:
        if p in tags:
            continue
        lp = p.lower()
        if lp in MATRIX_NAMES:
            tags[p] = "matrix"
        elif lp in ("words", "strs", "strings", "lines", "tokens", "names", "sentences"):
            tags[p] = "strlist"
        elif lp in LIST_NAMES or lp.endswith("list") or lp.endswith("arr") or lp.endswith("tup") or (lp.endswith("s") and len(lp) > 2 and lp not in STR_NAMES and lp not in INT_NAMES):
            tags[p] = "list"
        elif lp in STR_NAMES or "str" in lp or "text" in lp or "word" in lp:
            tags[p] = "str"
        elif lp in DICT_NAMES or "dict" in lp or "map" in lp:
            tags[p] = "dict"
        elif lp in INT_NAMES or lp.startswith("n") or lp.startswith("num"):
            tags[p] = "int"
        else:
            tags[p] = "int"
    return [tags[p] for p in params]


def _eval_call_arg(node):
    """Safely evaluate literal call-site arguments, plus bounded `const_seq * int_const` repeats."""
    try:
        return True, ast.literal_eval(node)
    except Exception:
        pass
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mult):
        for seq_node, cnt_node in ((node.left, node.right), (node.right, node.left)):
            try:
                cnt = ast.literal_eval(cnt_node)
                seq = ast.literal_eval(seq_node)
            except Exception:
                continue
            if isinstance(cnt, int) and not isinstance(cnt, bool) and 0 <= cnt <= 64 and isinstance(seq, (list, tuple, str)):
                if len(seq) * cnt <= 256:
                    return True, seq * cnt
    return False, None


def _tag_of_value(val):
    if isinstance(val, bool):
        return "int"
    if isinstance(val, int):
        return "int"
    if isinstance(val, float):
        return "float"
    if isinstance(val, str):
        return "str"
    if isinstance(val, (list, tuple)):
        if val and isinstance(val[0], (list, tuple)):
            return "matrix"
        if val and isinstance(val[0], str):
            return "strlist"
        if val and isinstance(val[0], float):
            return "floatlist"
        return "list"
    if isinstance(val, dict):
        return "dict"
    if isinstance(val, set):
        return "set"
    return "any"





# ordered most-adversarial first: a value no pair/element can match forces full scans
SECONDARY_STRATEGIES = {
    "big": lambda n: 3 * n + 7,
    "half": lambda n: max(1, n // 2),
    "n": lambda n: n,
    "zero": lambda n: 0,
    "one": lambda n: 1,
}


def _largest_prime_leq(n):
    if n < 2:
        return 2
    c = n
    while c > 2:
        if all(c % p for p in range(2, math.isqrt(c) + 1)):
            return c
        c -= 1
    return 2


PRIMARY_INT_STRATEGIES = {
    "n": lambda n: n,
    "prime": _largest_prime_leq,
    "odd": lambda n: n | 1,
}


def _list_unique(n, rng):
    lst = list(range(n))
    rng.shuffle(lst)
    return lst


LIST_STRATEGIES = {
    "reversed": lambda n, rng: list(range(n, 0, -1)),
    "unique": _list_unique,
    "random": lambda n, rng: [rng.randint(-n, 2 * n + 1) for _ in range(n)],
    "sorted": lambda n, rng: list(range(n)),
    "paired": lambda n, rng: list(range((n + 1) // 2)) + list(range(n // 2 - 1, -1, -1)),
}

def _make_palindrome_str(n, rng):
    if n <= 0:
        return ""
    letters = "abcdefghijklmnopqrstuvwxyz"
    half = "".join(rng.choice(letters) for _ in range(n // 2))
    mid = rng.choice(letters) if n % 2 else ""
    return half + mid + half[::-1]


def _make_alpha_str(mode, alpha, n, rng):
    """Build a benchmark string of length ~n from an AST-inferred character alphabet (e.g. '<>', '()[]{}')."""
    if n <= 0 or not alpha:
        return STR_STRATEGIES["random"](n, rng)
    if len(alpha) == 1:
        return alpha[0] * n
    c0, c1 = alpha[0], alpha[1]
    even_n = n if n < 2 else (n - (n & 1))
    if mode == "alpha_alt":
        unit = alpha if len(alpha) % 2 == 0 else (c0 + c1)
        reps = even_n // len(unit)
        rem = even_n - reps * len(unit)
        return unit * reps + (c0 * (rem // 2) + c1 * (rem - rem // 2))
    if mode == "alpha_nested":
        h = even_n // 2
        return c0 * h + c1 * (even_n - h)
    if mode == "alpha_blocks":
        blk_h = 6
        blk = c0 * blk_h + c1 * blk_h
        reps = even_n // len(blk)
        rem = even_n - reps * len(blk)
        return blk * reps + c0 * (rem // 2) + c1 * (rem - rem // 2)
    if mode == "alpha_dyck":
        out = []
        bal = 0
        for idx in range(even_n):
            rem = even_n - idx
            if bal == 0:
                out.append(c0)
                bal += 1
            elif bal >= rem:
                out.append(c1)
                bal -= 1
            elif rng.random() < 0.5:
                out.append(c0)
                bal += 1
            else:
                out.append(c1)
                bal -= 1
        return "".join(out)
    return "".join(rng.choice(alpha) for _ in range(n))


STR_STRATEGIES = {
    "random": lambda n, rng: "".join(rng.choice("abcdefghij") for _ in range(n)),
    "palindrome": _make_palindrome_str,
    "prime_len": lambda n, rng: "a" * _largest_prime_leq(max(2, n)),
    "words": lambda n, rng: " ".join("".join(rng.choice("abcdef") for _ in range(rng.randint(2, 6))) for _ in range(max(1, n // 5))),
    "alpha_blocks": lambda n, rng: _make_alpha_str("alpha_blocks", "<>", n, rng),
    "alpha_dyck": lambda n, rng: _make_alpha_str("alpha_dyck", "<>", n, rng),
    "alpha_nested": lambda n, rng: _make_alpha_str("alpha_nested", "<>", n, rng),
    "alpha_alt": lambda n, rng: _make_alpha_str("alpha_alt", "<>", n, rng),
}

STRATEGY = {"secondary": "half", "primary": "n", "list": "unique", "str": "random"}


def set_strategy(**kw):
    STRATEGY.update(kw)


def make_value(tag, n, rng, secondary=False, alpha=None):
    if tag == "int":
        if secondary:
            return SECONDARY_STRATEGIES[STRATEGY["secondary"]](n)
        return PRIMARY_INT_STRATEGIES[STRATEGY["primary"]](n)
    if tag == "float":
        if secondary:
            return 1e-9 if STRATEGY.get("secondary") == "big" else 0.5
        return float(n)
    if tag == "list":
        return LIST_STRATEGIES[STRATEGY["list"]](n, rng)
    if tag == "floatlist":
        return [float(v) + 0.375 for v in LIST_STRATEGIES[STRATEGY["list"]](n, rng)]
    if tag == "strlist":
        return ["".join(rng.choice("abcd") for _ in range(rng.randint(1, 4))) for _ in range(n)]
    if tag == "str":
        s_mode = STRATEGY.get("str", "random")
        if s_mode.startswith("alpha_") and alpha:
            return _make_alpha_str(s_mode, alpha, n, rng)
        if s_mode.startswith("alpha_"):
            return STR_STRATEGIES["random"](n, rng)
        return STR_STRATEGIES.get(s_mode, STR_STRATEGIES["random"])(n, rng)
    if tag == "matrix":
        m = max(1, int(math.sqrt(n)))
        return [[rng.randint(0, 9) for _ in range(m)] for _ in range(m)]
    if tag == "dict":
        return {i: rng.randint(0, n) for i in range(n)}
    if tag == "set":
        return set(rng.randint(0, 2 * n) for _ in range(n))
    return n



PROBE_CANDIDATES = {
    "str": "racecar",
    "list": [1, 2, 3, 2, 1],
    "floatlist": [1.0, 2.5, 4.0],
    "strlist": ["hello", "world"],
    "int": 5,
    "matrix": [[1, 2], [3, 4]],
    "dict": {1: 2, 3: 4},
    "set": {1, 2, 3},
    "float": 3.14,
}


def probe_signature_prioritized(fn, initial_tags):
    """Safely probes the function with small candidate inputs.
    If initial_tags fail with TypeError, ValueError, or AttributeError,
    tries candidate combinations until a compatible signature is found."""
    if not callable(fn) or not initial_tags:
        return list(initial_tags)
    # 1. Try initial_tags first
    try:
        args = [copy.deepcopy(PROBE_CANDIDATES.get(t, 5)) for t in initial_tags]
        with_deadline(fn, 0.04)(*args)
        return list(initial_tags)
    except (TypeError, ValueError, AttributeError):
        pass
    except (Exception, _Deadline):
        return list(initial_tags)

    # 2. Try alternatives: prioritize str, list, int, strlist, matrix (bounded so high-arity functions never stall)
    import itertools
    types = ["str", "list", "int", "strlist", "matrix", "dict"]
    for probes, combo in enumerate(itertools.product(types, repeat=len(initial_tags))):
        if probes >= 48:
            break
        if list(combo) == list(initial_tags):
            continue
        try:
            args = [copy.deepcopy(PROBE_CANDIDATES[t]) for t in combo]
            with_deadline(fn, 0.03)(*args)
            return list(combo)
        except (TypeError, ValueError, AttributeError, IndexError):
            continue
        except _Deadline:
            return list(initial_tags)
        except Exception:
            return list(combo)
    return list(initial_tags)


def make_args(tags, n, seed, shapes=None):
    """Benchmark-size inputs.  `shapes` ({SHAPE_KEY % index: shape}) makes structured arguments valid:
    pairs reference a sibling list, graphs are dicts of in-range neighbours, node ids come from the graph."""
    rng = random.Random(seed)
    args = []
    primary_done = False
    has_collection = any(t in ("list", "floatlist", "str", "matrix", "dict", "set", "strlist") for t in tags)
    graph = None
    span = n
    # build graphs first: node parameters are drawn from their keys
    graph_by_arg = {}
    for i, t in enumerate(tags):
        if t == "dict" and (shapes or {}).get(SHAPE_KEY % i) in ("dictlists", "pairsdict"):
            graph_by_arg[i] = make_graph(n, rng, dense=False)
    for i, t in enumerate(tags):
        shape = (shapes or {}).get("_arg%d" % i)
        if shape == "node" and graph_by_arg:
            graph = next(iter(graph_by_arg.values()))
            args.append(list(graph)[n % len(graph)])
            continue
        if t in ("int", "float"):
            if graph is not None and t == "int":
                args.append(list(graph)[n % len(graph)])
                continue
            if shape == "digit_int" and t == "int" and not has_collection:
                d = max(12, min(max(12, n), 200))
                rep = "7391846259" * ((d + 9) // 10)
                val = int(rep[:d]) ^ (rng.randint(1, 997))
                args.append(val)
                primary_done = True
                continue
            eff_n = min(max(1, n), 5) if shape == "exp_int" else n
            if has_collection:
                args.append(min(5, make_value(t, eff_n, rng, secondary=True)) if shape == "exp_int" else make_value(t, eff_n, rng, secondary=True))
            else:
                args.append(make_value(t, eff_n, rng, secondary=primary_done))
                primary_done = True
        elif shape == "pairs" and t in ("list", "matrix"):
            # shape wins over the tag: the probe often (mis)tags a list-of-pairs as "matrix" because a
            # 2x2 probe happens to unpack. Pairs must be valid queries into a sibling list of length ~span.
            qs = []
            for j in range(max(1, n // 4)):
                lo = rng.randint(0, max(0, span - 1))
                qs.append([lo, rng.randint(lo, max(0, span - 1))])
            args.append(qs)
        elif shape == "matrix" and t == "list":
            m = max(1, int(math.sqrt(n)))
            args.append([[rng.randint(0, 9) for _ in range(m)] for _ in range(m)])
        elif shape in ("dictlists", "pairsdict") and t == "dict":
            graph = graph_by_arg.get(i) or make_graph(n, rng, dense=False)
            graph_by_arg[i] = graph
            args.append(graph)
        else:
            alpha = (shapes or {}).get("_alpha%d" % i) if t == "str" else None
            v = make_value(t, n, rng, alpha=alpha)
            if isinstance(v, list) and v:
                span = len(v)
            args.append(v)
    return args




# --------------------------------------------------------------------------
# Static complexity analyzer
# --------------------------------------------------------------------------
_ELEM_METHODS = {".lower", ".upper", ".strip", ".isalnum", ".isalpha", ".isdigit", ".isspace", ".startswith", ".endswith",
                 ".casefold", ".title", ".capitalize", ".swapcase", ".islower", ".isupper", ".isnumeric"}


def _inframe_memo(fn):
    """True when a function keeps its memo lookup inside its own frame
    (`_hit = _memo[key]` inside try/except KeyError/TypeError) — the depth-preserving memo."""
    return any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id.endswith("_memo")
               for n in ast.walk(fn))


class StaticAnalyzer:
    def __init__(self, tree):
        self.tree = tree
        self.functions = {}  # name -> FunctionDef
        for n in ast.walk(tree):
            if isinstance(n, ast.FunctionDef):
                self.functions[n.name] = n
        self.fn_cost = {}
        self.fn_space = {}
        self.fn_notes = {}
        self.set_like = set()
        self.log_len_vars = set()
        self.sqrt_len_vars = set()
        self._collect_set_like(tree)
        self._stack = []
        self._elem = []

    # -- helpers -----------------------------------------------------------
    def _is_str_of_int(self, node):
        if isinstance(node, ast.Call) and is_name(node.func, "str") and len(node.args) == 1:
            a0 = node.args[0]
            if isinstance(a0, ast.Name) and a0.id.lower() not in LIST_NAMES and a0.id.lower() not in STR_NAMES and a0.id.lower() not in MATRIX_NAMES:
                return True
            if isinstance(a0, ast.Call) and call_name(a0) in ("abs", "int"):
                return True
        if isinstance(node, ast.Call) and call_name(node) == ".encode" and isinstance(node.func, ast.Attribute):
            return self._is_str_of_int(node.func.value)
        return False

    def _collect_set_like(self, tree):
        sqrt_candidates = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                nm = n.targets[0].id
                v = n.value
                if isinstance(v, ast.IfExp) and isinstance(v.orelse, ast.Constant) and v.orelse.value is None:
                    v = v.body
                if isinstance(v, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp)):
                    self.set_like.add(nm)
                elif isinstance(v, ast.Call) and call_name(v) in SET_LIKE_CALLS:
                    self.set_like.add(nm)
                if self._is_str_of_int(v):
                    self.log_len_vars.add(nm)
                if isinstance(v, ast.List) and not v.elts:
                    sqrt_candidates.setdefault(nm, True)
            if isinstance(n, ast.FunctionDef):
                for a in n.args.args:
                    lp = a.arg.lower()
                    if lp in DICT_NAMES or (a.annotation is not None and any(k in ast.unparse(a.annotation).lower() for k in ("dict", "set", "mapping"))):
                        self.set_like.add(a.arg)
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
                nm = n.func.value.id
                if nm in sqrt_candidates and n.func.attr in ("append", "extend"):
                    lps = enclosing_loops(n)
                    if len(lps) == 1 and isinstance(lps[0], ast.For) and self.iter_count(lps[0].iter, None) == CSQRT:
                        pass
                    else:
                        sqrt_candidates[nm] = False
        for nm, ok in sqrt_candidates.items():
            if ok and any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, nm) and n.func.attr == "append"
                for n in ast.walk(tree)
            ):
                self.sqrt_len_vars.add(nm)

    def is_memoized(self, fn):
        if _is_memo_wrapper(fn) or _inframe_memo(fn):
            return True
        for d in fn.decorator_list:
            s = ast.unparse(d)
            if "cache" in s or "memo" in s.lower():
                return True
        src = ast.unparse(fn)
        for n in ast.walk(fn):
            if isinstance(n, ast.Compare) and len(n.ops) == 1 and isinstance(n.ops[0], (ast.In, ast.NotIn)):
                rhs = n.comparators[0]
                if isinstance(rhs, ast.Name) and (rhs.id.lower() in ("memo", "cache", "dp", "seen", "table", "lookup") or rhs.id in self.set_like):
                    if ".get(" in src or rhs.id + "[" in src:
                        return True
        return False

    def iter_count(self, iter_node, fn):
        """how many iterations does `for _ in iter_node` run (as Cx)"""
        if isinstance(iter_node, ast.Call) and is_name(iter_node.func, "range"):
            args = iter_node.args
            if all(is_const_int(a) for a in args):
                return C1
            for a in args:
                for sub in ast.walk(a):
                    if isinstance(sub, ast.BinOp) and isinstance(sub.op, (ast.Pow, ast.LShift)) and not isinstance(sub.right, ast.Constant):
                        return Cx(e=2)
                    if isinstance(sub, ast.Call) and call_name(sub) in ("pow", ".factorial", "factorial") and sub.args:
                        if not isinstance(sub.args[-1], ast.Constant):
                            return Cx(e=2)
            src = ast.unparse(iter_node)
            if "** 0.5" in src or "sqrt(" in src or "isqrt(" in src:
                return CSQRT
            if "log" in src or "bit_length(" in src:
                return CLOG
            # range(len(x)//2) etc are still linear
            return CN
        if isinstance(iter_node, (ast.List, ast.Tuple, ast.Set)):
            return C1
        if isinstance(iter_node, ast.Constant):
            return C1
        if isinstance(iter_node, ast.Call):
            cn = call_name(iter_node)
            if cn in ("permutations",):
                return Cx(fact=True)
            if cn in ("combinations",):
                return Cx(2)
            if cn in ("product",):
                return Cx(len(iter_node.args) or 2)
        return CN

    def _is_amortized_inner_while(self, node, fn):
        """Recognize amortized O(1) inner `while` loops inside a single outer `for` loop:
          1) Monotonic stack/deque: `while dq and ...: dq.pop()` where `dq` gets O(1) pushes per outer step.
          2) Monotone two-pointer: `while ...: left += 1` where `left` is never reset inside the outer `for`."""
        if fn is None:
            return False
        loops = enclosing_loops(node)
        if len(loops) != 1 or not isinstance(loops[0], ast.For):
            return False
        outer_for = loops[0]
        test_ids = node_names(node.test)
        # Map bound-method aliases (`_pop = dq.pop`, `_ap = dq.append`) inside `fn`
        pop_alias, push_alias = {}, {}
        for st in ast.walk(fn):
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                v = st.value
                if isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name):
                    if v.attr in ("pop", "popleft"):
                        pop_alias[st.targets[0].id] = v.value.id
                    elif v.attr in ("append", "appendleft"):
                        push_alias[st.targets[0].id] = v.value.id

        def _popped_container(stmt):
            call = None
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                call = stmt.value
            elif isinstance(stmt, ast.Assign) and isinstance(stmt.value, ast.Call):
                call = stmt.value
            if call is None or call.args or call.keywords:
                return None
            if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.attr in ("pop", "popleft"):
                return call.func.value.id
            if isinstance(call.func, ast.Name) and call.func.id in pop_alias:
                return pop_alias[call.func.id]
            return None

        # Check Case 1: unconditional pop at top level of `while` body
        for st in node.body:
            stk = _popped_container(st)
            if stk and stk in test_ids:
                # Ensure `stk` is not pushed inside `node` and not reset inside `outer_for`
                reassigned_in_for = any(
                    isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == stk for t in x.targets)
                    for x in ast.walk(outer_for)
                )
                pushed_in_while = any(
                    isinstance(x, ast.Call) and (
                        (isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name) and x.func.value.id == stk and x.func.attr in ("append", "appendleft", "extend"))
                        or (isinstance(x.func, ast.Name) and push_alias.get(x.func.id) == stk)
                    )
                    for x in ast.walk(node)
                )
                if not reassigned_in_for and not pushed_in_while:
                    return True

        # Check Case 2: unconditional monotone pointer increment `left += 1`
        for st in node.body:
            ptr = None
            if isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name) and isinstance(st.op, ast.Add) \
                    and is_const_int(st.value) and st.value.value >= 1:
                ptr = st.target.id
            if ptr and ptr in test_ids:
                bad_writes = 0
                for x in ast.walk(outer_for):
                    if x is st:
                        continue
                    if isinstance(x, ast.Assign) and any(isinstance(t, ast.Name) and t.id == ptr for t in x.targets):
                        bad_writes += 1
                    elif isinstance(x, ast.AugAssign) and isinstance(x.target, ast.Name) and x.target.id == ptr:
                        bad_writes += 1
                if bad_writes == 0:
                    return True
        return False

    def while_count(self, node, fn=None):
        if self._is_amortized_inner_while(node, fn):
            if fn is not None:
                notes = self.fn_notes.setdefault(fn.name, [])
                msg = "amortized O(1) inner while loop (monotonic stack/deque or two-pointer)"
                if msg not in notes:
                    notes.append(msg)
            return C1
        test_names = node_names(node.test)
        src_body = node.body
        log_like = False
        linear_like = False
        for n in ast.walk(ast.Module(body=src_body, type_ignores=[])):
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name) and n.target.id in test_names:
                if isinstance(n.op, (ast.FloorDiv, ast.Div, ast.RShift, ast.LShift, ast.Mult)):
                    log_like = True
                else:
                    linear_like = True
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name) and t.id in test_names:
                        v = n.value
                        if isinstance(v, ast.BinOp) and isinstance(v.op, (ast.FloorDiv, ast.Div, ast.RShift, ast.LShift, ast.Mult)):
                            log_like = True
                        elif isinstance(v, ast.BinOp) and isinstance(v.op, (ast.Add, ast.Sub)):
                            # binary search: lo = mid + 1 / hi = mid - 1
                            if "mid" in ast.unparse(v).lower():
                                log_like = True
                            else:
                                linear_like = True
                        elif isinstance(v, ast.Call) and call_name(v) in (".pop", ".popleft"):
                            linear_like = True
                        else:
                            linear_like = True
        body_src = ast.unparse(ast.Module(body=src_body, type_ignores=[]))
        if ("// 2" in body_src or "/ 2" in body_src or ">> 1" in body_src or "* 2" in body_src) and not linear_like:
            log_like = True
        if log_like and not linear_like:
            return CLOG
        # `while n % i == 0: n //= i` style factorization, GCD -> log
        if "%" in ast.unparse(node.test) and log_like:
            return CLOG
        return CN

    # -- expression cost ----------------------------------------------------
    def expr_cost(self, node, fn):
        cost = C1
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                cost = cost | self.call_cost(n, fn)
            elif isinstance(n, ast.Compare):
                for op, rhs in zip(n.ops, n.comparators):
                    if isinstance(op, (ast.In, ast.NotIn)):
                        cost = cost | self.membership_cost(rhs)
            elif isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                cost = cost | self.comp_cost(n, fn)
            elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice):
                if isinstance(n.value, ast.Name) and n.value.id in self.sqrt_len_vars:
                    cost = cost | CSQRT
                elif isinstance(n.value, ast.Name) and n.value.id in self.log_len_vars:
                    cost = cost | CLOG
                else:
                    cost = cost | CN
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Pow):
                cost = cost | CLOG
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and (
                    isinstance(n.left, (ast.List, ast.ListComp)) or isinstance(n.right, (ast.List, ast.ListComp))):
                cost = cost | CN
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add) and (
                    (isinstance(n.left, ast.Name) and n.left.id in self.sqrt_len_vars)
                    or (isinstance(n.right, ast.Subscript) and isinstance(n.right.value, ast.Name) and n.right.value.id in self.sqrt_len_vars)):
                cost = cost | CSQRT
        return cost

    def membership_cost(self, rhs):
        if isinstance(rhs, (ast.Set, ast.Dict, ast.SetComp, ast.DictComp)):
            return C1
        if isinstance(rhs, ast.Name):
            return C1 if rhs.id in self.set_like else CN
        if isinstance(rhs, ast.Call):
            cn = call_name(rhs)
            if cn in (".keys", "set", "dict", "range", "frozenset", ".fromkeys", "Counter", ".Counter"):
                return C1
            return CN
        if isinstance(rhs, ast.Constant):
            return C1
        if isinstance(rhs, (ast.List, ast.Tuple)):
            return C1
        return CN

    def comp_cost(self, node, fn):
        elem = set()
        for gen in node.generators:
            elem |= node_names(gen.target)
        self._elem.append(elem)
        try:
            return self._comp_cost_inner(node, fn)
        finally:
            self._elem.pop()

    def _comp_cost_inner(self, node, fn):
        total = C1
        for gen in node.generators:
            total = total * self.iter_count(gen.iter, fn)
            for cond in gen.ifs:
                total = total * self.expr_cost(cond, fn)
        if isinstance(node, ast.DictComp):
            inner = self.expr_cost(node.key, fn) | self.expr_cost(node.value, fn)
        else:
            inner = self.expr_cost(node.elt, fn)
        return total * inner

    def call_cost(self, node, fn):
        cn = call_name(node)
        if cn is None:
            return C1
        if (cn in _ELEM_METHODS and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
                and any(node.func.value.id in e for e in self._elem)):
            return C1          # per-element string method: elements are pieces of the input, O(1) in the input size
        if cn in self.functions and isinstance(node.func, ast.Name):
            return self.function_cost(cn)
        if cn in ("sorted", ".sort", ".most_common"):
            return CNLOGN
        if cn in ("sum", "max", "min", "len", "list", "tuple", "set", "any", "all", "reversed",
                  "enumerate", "zip", "map", "filter", "dict", "frozenset", ".copy", ".join",
                  ".count", ".index", ".remove", ".extend", ".split", ".replace", ".find", ".reverse",
                  ".values", ".keys", ".items", ".lower", ".upper", ".strip", "Counter", ".Counter", "_count_elements", "._count_elements", "deepcopy",
                  ".union", ".intersection", ".difference", "isinstance", ".startswith", ".endswith",
                  ".fromkeys", ".from_iterable", ".encode", ".decode", ".translate", "accumulate", ".accumulate"):
            if cn == "len":
                return C1
            if cn in ("enumerate", "zip", "map", "filter", "reversed", "isinstance", ".from_iterable"):
                return C1
            if cn in ("sum", "max", "min") and node.args and isinstance(node.args[0], ast.GeneratorExp):
                return self.comp_cost(node.args[0], fn)
            if cn in ("max", "min") and len(node.args) >= 2:
                return C1
            if cn == ".encode" and self._is_str_of_int(node):
                return CLOG
            if node.args and isinstance(node.args[0], ast.Name):
                if node.args[0].id in self.log_len_vars:
                    return CLOG
                if node.args[0].id in self.sqrt_len_vars:
                    return CSQRT
            return CN
        if cn in (".insert", ".pop") and node.args and not (cn == ".pop" and not node.args):
            # pop(0)/insert(0, x) are linear; pop() constant
            if cn == ".pop" and node.args and is_const_int(node.args[0]) and node.args[0].value == -1:
                return C1
            return CN
        base_cn = cn.lstrip(".")
        if base_cn in ("factorial", "perm", "comb", "prod"):
            return CN
        if base_cn in ("pow", "gcd", "lcm", "isqrt", "bisect", "bisect_left", "bisect_right", "insort", "heappush", "heappop", "log", "log2", "bit_length", "bit_count"):
            return CLOG
        if base_cn in ("permutations",):
            return Cx(fact=True)
        if base_cn in ("combinations", "combinations_with_replacement"):
            if len(node.args) >= 2 and is_const_int(node.args[1]) and node.args[1].value >= 0:
                return Cx(p=max(1, min(4, node.args[1].value)))
            return Cx(e=2)
        if base_cn == "product" and any(kw.arg == "repeat" and not is_const_int(kw.value) for kw in node.keywords):
            return Cx(e=2)
        if cn == "range":
            return C1
        if cn in self.functions and isinstance(node.func, ast.Name):
            return self.function_cost(cn)
        return C1

    # -- statement cost ------------------------------------------------------
    def stmts_cost(self, stmts, fn):
        total = C1
        for s in stmts:
            total = total | self.stmt_cost(s, fn)
        return total

    def stmt_cost(self, s, fn):
        if isinstance(s, ast.For):
            iters = self.iter_count(s.iter, fn)
            self._elem.append(node_names(s.target))
            try:
                body = self.stmts_cost(s.body, fn)
            finally:
                self._elem.pop()
            setup = self.expr_cost(s.iter, fn)
            cost = (iters * body) | setup | self.stmts_cost(s.orelse, fn)
            # recursion inside a loop:  for i in range(n): f(n-1)  => n!
            if fn is not None and self._recursive_call_in(s.body, fn.name) and iters.p >= 1:
                self.fn_notes.setdefault(fn.name, []).append("recursive call inside a loop over n (factorial growth)")
                cost = cost | Cx(fact=True)
            return cost
        if isinstance(s, ast.While):
            return (self.while_count(s, fn) * (self.stmts_cost(s.body, fn) | self.expr_cost(s.test, fn))) | self.stmts_cost(s.orelse, fn)
        if isinstance(s, ast.If):
            return self.expr_cost(s.test, fn) | self.stmts_cost(s.body, fn) | self.stmts_cost(s.orelse, fn)
        if isinstance(s, (ast.With, ast.Try)):
            c = self.stmts_cost(s.body, fn)
            for _, lst in iter_stmt_lists(s):
                c = c | self.stmts_cost(lst, fn)
            return c
        if isinstance(s, ast.FunctionDef):
            return C1  # defining is O(1); cost is accounted at call sites
        if isinstance(s, ast.ClassDef):
            return C1
        if isinstance(s, (ast.Expr, ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign)):
            c = C1
            for n in ast.iter_child_nodes(s):
                c = c | self.expr_cost(n, fn)
            # string concatenation in a loop: both s += x and s = s + x (linear copy O(n²))
            is_str_concat = False
            if isinstance(s, ast.AugAssign) and isinstance(s.op, ast.Add) and isinstance(s.target, ast.Name):
                if self._looks_like_str(s.target.id, fn):
                    is_str_concat = True
            elif isinstance(s, ast.Assign) and len(s.targets) == 1 and isinstance(s.targets[0], ast.Name):
                target_id = s.targets[0].id
                if isinstance(s.value, ast.BinOp) and isinstance(s.value.op, ast.Add):
                    if (is_name(s.value.left, target_id) or is_name(s.value.right, target_id)) and self._looks_like_str(target_id, fn):
                        is_str_concat = True
            if is_str_concat and enclosing_loops(s):
                c = c | CN
                if fn is not None:
                    self.fn_notes.setdefault(fn.name, []).append("repeated string concatenation inside loop copies string (O(n²) total)")
            if isinstance(s, ast.AugAssign) and isinstance(s.op, ast.Add) and isinstance(s.value, (ast.List, ast.ListComp)):
                c = c | CN
            return c
        return C1

    def _looks_like_str(self, name, fn):
        scope = fn if fn is not None else self.tree
        name_lower = name.lower()
        if "str" in name_lower or "text" in name_lower or "word" in name_lower or "chars" in name_lower or "orig" in name_lower:
            return True
        for n in ast.walk(scope):
            if isinstance(n, ast.Assign) and any(is_name(t, name) for t in n.targets):
                if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                    return True
                if isinstance(n.value, ast.JoinedStr):
                    return True
                if isinstance(n.value, ast.Call) and call_name(n.value) in (".join", "str", "chr", ".lower", ".upper", ".strip"):
                    return True
            if isinstance(n, ast.AugAssign) and is_name(n.target, name):
                if isinstance(n.value, (ast.Constant,)) and isinstance(n.value.value, str):
                    return True
                if isinstance(n.value, ast.JoinedStr):
                    return True
                if isinstance(n.value, ast.Call) and call_name(n.value) in ("str", "chr"):
                    return True
        return False

    def _recursive_call_in(self, stmts, name):
        for s in stmts:
            for n in ast.walk(s):
                if isinstance(n, ast.Call) and is_name(n.func, name):
                    return True
        return False

    # -- recursion ----------------------------------------------------------
    def recursion_info(self, fn):
        calls = []
        for n in ast.walk(fn):
            if isinstance(n, ast.Call) and is_name(n.func, fn.name):
                # ignore calls in nested defs
                calls.append(n)
        if not calls:
            return None
        params = [a.arg for a in fn.args.args]
        reductions = []
        for c in calls:
            red = "unknown"
            for a in c.args:
                src = ast.unparse(a)
                if isinstance(a, ast.BinOp) and isinstance(a.op, (ast.FloorDiv, ast.Div, ast.RShift)):
                    red = "halve"
                elif isinstance(a, ast.Subscript) and isinstance(a.slice, ast.Slice):
                    sl = a.slice
                    if ("mid" in src.lower()) or ("// 2" in src) or ("len(" in src and "/" in src):
                        red = "halve"
                    else:
                        red = "subtract"
                elif isinstance(a, ast.BinOp) and isinstance(a.op, (ast.Sub, ast.Add)) and any(is_name(x) and x.id in params for x in (a.left, a.right)):
                    red = "subtract"
                elif "mid" in src.lower():
                    red = "halve"
                elif isinstance(a, ast.Name) and a.id in params:
                    continue
                elif isinstance(a, ast.BinOp):
                    red = "subtract"
                if red != "unknown":
                    break
            reductions.append(red)
        return {"count": len(calls), "reductions": reductions}

    def function_cost(self, name):
        if name in self._stack:
            return C1   # recursion handled separately: while costing X, a self-call is a memo hit / base step
        if name in self.fn_cost:
            return self.fn_cost[name]
        fn = self.functions[name]
        self._stack.append(name)
        # memo wrapper (`try: _cached() except TypeError: _orig()`): cost = states × per-state work,
        # where states come from the ORIGINAL body's recursive calls (which target this wrapper)
        _wrap_pair = _is_memo_wrapper(fn)
        _impl = None
        if _wrap_pair is not None and _wrap_pair[0] in self.functions:
            _impl = self.functions[_wrap_pair[0]]
        elif _inframe_memo(fn):
            _impl = fn
        if _impl is not None:
            # memoised recursion: O(n^k) distinct states x per-state work. Recursive self-calls inside
            # the memoised body are O(1) (cache hit), so they must be suppressed while costing it.
            _rcalls = [n for n in ast.walk(_impl) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                       and n.func.id in (name, _impl.name)]
            _k = len(_varying_params(_impl, _rcalls)) or 1
            self._stack.append(_impl.name)
            try:
                _work = self.stmts_cost(_impl.body, _impl)
            finally:
                self._stack.pop()
            total = Cx(_k) * _work
            self.fn_notes.setdefault(name, []).append(f"memoized recursion: O(n^{_k}) distinct states x {_work} work each")
            space = Cx(_k)
            self.fn_cost[name] = total
            self.fn_space[name] = space
            self._stack.pop()
            return total
        # body cost excluding recursive calls
        body = self.stmts_cost(fn.body, fn)
        rec = self.recursion_info(fn)
        notes = self.fn_notes.setdefault(name, [])
        space = C1
        if rec:
            a = rec["count"]
            reds = rec["reductions"]
            memo = self.is_memoized(fn)
            halve = all(r == "halve" for r in reds) and reds
            if memo:
                rec_calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and is_name(n.func, fn.name)]
                int_args = [a.arg for a in fn.args.args if a.arg in ("n", "num", "m", "k", "x", "size", "count")]
                k = len(_varying_params(fn, rec_calls) or int_args) or 1
                total = Cx(k) * body
                notes.append(f"memoized recursion: O(n^{k}) distinct states × {body} work each")
                space = Cx(k)
            elif halve:
                d = body.p
                logb_a = math.log2(max(a, 1))
                if abs(d - logb_a) < 1e-9:
                    total = Cx(d, body.l + 1)
                elif d > logb_a:
                    total = Cx(d, body.l)
                else:
                    total = Cx(logb_a, body.l)
                notes.append(f"divide & conquer: {a} call(s) on half-size input, {body} work per level (master theorem)")
                space = CLOG if a == 1 else CN
            elif a == 1:
                total = CN * body
                notes.append(f"linear recursion: depth n, {body} work per call")
                space = CN
            elif self._has_loop_recursion(fn):
                total = Cx(fact=True)
                notes.append("recursive call inside a loop over n (factorial growth)")
                space = CN
            else:
                total = Cx(e=a) * Cx(body.p, body.l)
                notes.append(f"{a} recursive calls per invocation, each reducing n by a constant → {a}^n call tree")
                space = CN
        else:
            total = body
        # space heuristics
        for n in ast.walk(fn):
            if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp)):
                space = space | Cx(len(n.generators))
            if isinstance(n, ast.Call) and call_name(n) in ("list", "set", "dict", "sorted", "Counter", "defaultdict", "deque"):
                space = space | CN
            if isinstance(n, ast.Call) and call_name(n) in (".append", ".add") and len(enclosing_loops(n)) >= 1:
                space = space | Cx(min(len(enclosing_loops(n)), 2)) if self._is_2d_build(n) else space | CN
        self.fn_cost[name] = total
        self.fn_space[name] = space
        self._stack.pop()
        return total

    def _is_2d_build(self, call):
        return False

    def _has_loop_recursion(self, fn):
        for n in ast.walk(fn):
            if isinstance(n, (ast.For, ast.While)):
                if self._recursive_call_in(n.body, fn.name):
                    return True
        return False

    def analyze(self):
        result = {"functions": [], "overall": None, "overall_space": None, "notes": []}
        overall = C1
        overall_space = C1
        for name in list(self.functions):
            c = self.function_cost(name)
            fn = self.functions[name]
            result["functions"].append({
                "name": name,
                "time": str(c),
                "rank": c.rank(),
                "space": str(self.fn_space.get(name, C1)),
                "params": [a.arg for a in fn.args.args],
                "notes": self.fn_notes.get(name, []),
                "line": fn.lineno,
                "conditional": self._conditional_costs(fn),
            })
            overall = overall | c
            overall_space = overall_space | self.fn_space.get(name, C1)
        top = [s for s in self.tree.body if not isinstance(s, (ast.FunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom))]
        top_cost = self.stmts_cost(top, None)
        result["top_level"] = str(top_cost)
        overall = overall | top_cost
        result["overall"] = str(overall)
        result["overall_rank"] = overall.rank()
        result["overall_space"] = str(overall_space)
        return result


# --------------------------------------------------------------------------
# Program execution / benchmarking
# --------------------------------------------------------------------------
class ExecResult:
    def __init__(self):
        self.ok = True
        self.error = None
        self.stdout = ""
        self.times = []
        self.namespace = None


def run_program(code, repeats=5, budget=1.0, stdin=""):
    res = ExecResult()
    try:
        compiled = compile(code, "<user_code>", "exec")
    except SyntaxError as e:
        res.ok = False
        res.error = f"SyntaxError: {e.msg} (line {e.lineno})"
        return res
    total = 0.0
    for i in range(repeats):
        ns = {"__name__": "__main__"}
        buf = io.StringIO()
        old = sys.stdout
        old_in = sys.stdin
        sys.stdout = buf
        sys.stdin = io.StringIO(stdin)
        t0 = time.perf_counter()
        try:
            with_deadline(exec, max(0.25, float(budget)))(compiled, ns)
            dt = time.perf_counter() - t0
        except _Deadline:
            dt = time.perf_counter() - t0
            res.ok = False
            res.error = f"TimeoutError: program execution exceeded {max(0.25, float(budget)):.2f}s"
        except RecursionError:
            dt = time.perf_counter() - t0
            res.ok = False
            res.error = f"RecursionError: maximum recursion depth exceeded (sandbox limit ≈ {sys.getrecursionlimit()} frames)"
        except BaseException as e:  # noqa
            dt = time.perf_counter() - t0
            res.ok = False
            res.error = f"{type(e).__name__}: {e}"
        finally:
            sys.stdout = old
            sys.stdin = old_in
        if i == 0:
            res.stdout = buf.getvalue()
            res.namespace = ns
        res.times.append(dt)
        total += dt
        if not res.ok or total > budget:
            break
    return res


MODELS = [
    ("O(1)", lambda n: 1.0, 0),
    ("O(log n)", lambda n: math.log2(n + 1), 1),
    ("O(√n)", lambda n: math.sqrt(n), 5),
    ("O(n)", lambda n: n, 10),
    ("O(n log n)", lambda n: n * math.log2(n + 1), 11),
    ("O(n²)", lambda n: n * n, 20),
    ("O(n³)", lambda n: n ** 3, 30),
    ("O(2^n)", lambda n: 2.0 ** min(n, 1000), 52),
]


def fit_growth(points):
    """Robust empirical growth estimation.

    1. Compute the log-log slope between consecutive measurements.
    2. Take the median slope (robust to single outliers such as cache-miss cliffs).
    3. Compare against the slope each canonical model would produce over the
       same sizes and pick the closest one, with a slight preference for
       simpler models (Occam).  Also reports R² of a least-squares fit.
    """
    pts = sorted((n, t) for n, t in points if t > 0 and n > 0)
    if len(pts) < 3:
        return None
    nmax = pts[-1][0]

    def slopes(fn_vals):
        out = []
        for (n1, v1), (n2, v2) in zip(fn_vals, fn_vals[1:]):
            if n2 > n1 and v1 > 0 and v2 > 0:
                out.append(math.log(v2 / v1) / math.log(n2 / n1))
        return out

    def median(xs):
        xs = sorted(xs)
        k = len(xs)
        return xs[k // 2] if k % 2 else 0.5 * (xs[k // 2 - 1] + xs[k // 2])

    meas = slopes(pts)
    if not meas:
        return None
    m_slope = median(meas)
    # trimmed mean of the upper half of the series (less start-up overhead)
    tail = meas[len(meas) // 2:] if len(meas) >= 4 else meas
    t_slope = median(tail)
    use_slope = 0.5 * (m_slope + t_slope)

    details = []
    best = None
    tmax = pts[-1][1]
    for label, g, rank in MODELS:
        if label == "O(2^n)" and nmax > 64:
            continue
        try:
            gv = [(n, g(n)) for n, _ in pts]
        except OverflowError:
            continue
        ms = slopes(gv)
        if not ms:
            continue
        model_slope = median(ms)
        dist = abs(model_slope - use_slope)
        # least squares (with intercept) for an R² figure
        gmax = max(v for _, v in gv) or 1.0
        gs = [v / gmax for _, v in gv]
        ts = [t / tmax for _, t in pts]
        k = len(pts)
        sg = sum(gs); st = sum(ts); sgg = sum(x * x for x in gs); sgt = sum(x * y for x, y in zip(gs, ts))
        den = k * sgg - sg * sg
        if abs(den) < 1e-12:
            c, b = 0.0, st / k
        else:
            c = (k * sgt - sg * st) / den
            b = (st - c * sg) / k
        resid = sum((t - (c * x + b)) ** 2 for x, t in zip(gs, ts))
        tot = sum((t - st / k) ** 2 for t in ts) or 1e-12
        r2 = max(0.0, 1 - resid / tot)
        score = dist + 0.004 * rank
        details.append({"model": label, "r2": round(r2, 4), "rank": rank, "score": round(score, 4), "model_slope": round(model_slope, 2)})
        if best is None or score < best["score"]:
            best = details[-1]
    if best is None:
        return None
    return {"label": best["model"], "r2": best["r2"], "rank": best["rank"], "slope": round(use_slope, 2),
            "candidates": sorted(details, key=lambda d: d["score"])[:4]}


def time_call(fn, args_factory, min_time=0.012, max_reps=2000, batches=3):
    """returns best per-call time in seconds (min over batches)."""
    def prep():
        a = args_factory()
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()
        return a
    a = prep()
    t0 = time.perf_counter()
    fn(*a)
    dt = time.perf_counter() - t0
    if dt >= min_time:
        best = dt
        extra = 2 if dt < 0.1 else (1 if dt < 0.3 else 0)
        if extra:  # slow call: min of several single-call samples instead of one noisy sample
            for _ in range(extra):
                a2 = prep()
                t1 = time.perf_counter()
                fn(*a2)
                best = min(best, time.perf_counter() - t1)
        return best
    # does the function mutate its arguments? (if not we can reuse one input set)
    try:
        mutates = _normalize(a) != _normalize(args_factory())
    except Exception:
        mutates = True
    reps = min(max_reps, max(3, int(min_time / max(dt, 1e-7))))
    if mutates:
        size = _approx_size(a)
        reps = max(2, min(reps, int(4_000_000 // max(size, 1))))
    samples = []
    clear = hasattr(fn, "cache_clear")
    gc.collect()
    gc_was = gc.isenabled()
    gc.disable()
    try:
        return _timed_batches(fn, prep, reps, mutates, clear, samples, batches)
    finally:
        if gc_was:
            gc.enable()


def _timed_batches(fn, prep, reps, mutates, clear, samples, batches=3):
    a = None
    for _ in range(batches):
        argsets = [prep() for _ in range(reps)] if mutates else None
        if not mutates:
            a = prep()
        t0 = time.perf_counter()
        if mutates:
            for a in argsets:
                if clear:
                    fn.cache_clear()
                fn(*a)
        elif clear:
            for _ in range(reps):
                fn.cache_clear()
                fn(*a)
        else:
            for _ in range(reps):
                fn(*a)
        dt = (time.perf_counter() - t0) / reps
        samples.append(dt)
        if sum(samples) * reps > 0.4:
            break
    return min(samples)


def _approx_size(args):
    total = 1
    for a in args:
        try:
            if isinstance(a, (list, str, dict, set, tuple)):
                total += len(a)
                if isinstance(a, list) and a and isinstance(a[0], list):
                    total += len(a) * len(a[0])
        except Exception:
            pass
    return total



class _Deadline(BaseException):
    pass


def with_deadline(fn, seconds):
    """Wrap fn so a single call is aborted after `seconds` (zero-overhead ITIMER_REAL on CPython main thread, sys.settrace fallback in Pyodide/nested calls)."""
    import signal as _sig
    import threading as _thr

    def wrapper(*a, **k):
        use_itimer = (
            hasattr(_sig, "setitimer")
            and hasattr(_sig, "ITIMER_REAL")
            and _thr.current_thread() is _thr.main_thread()
            and sys.gettrace() is None
        )
        if use_itimer:
            try:
                cur_rem, _ = _sig.getitimer(_sig.ITIMER_REAL)
                if cur_rem > 0:
                    use_itimer = False
            except Exception:
                use_itimer = False
        if use_itimer:
            def _alarm_handler(signum, frame):
                raise _Deadline()
            old_h = _sig.getsignal(_sig.SIGALRM)
            try:
                _sig.signal(_sig.SIGALRM, _alarm_handler)
                _sig.setitimer(_sig.ITIMER_REAL, max(0.001, float(seconds)), 0.01)
                return fn(*a, **k)
            finally:
                _sig.setitimer(_sig.ITIMER_REAL, 0.0)
                _sig.signal(_sig.SIGALRM, old_h)

        end = time.perf_counter() + seconds
        cnt = [0]

        def tracer(frame, event, arg):
            cnt[0] += 1
            if (cnt[0] & 511) == 0 and time.perf_counter() > end:
                raise _Deadline()
            return tracer
        old = sys.gettrace()
        sys.settrace(tracer)
        try:
            return fn(*a, **k)
        finally:
            sys.settrace(old)
    wrapper.__wrapped__ = fn
    return wrapper


def choose_adversarial_strategy(fn, tags, exp_like=False, shapes=None):
    """Adversarial input search: try several input shapes at a calibration size and
    keep the combination that makes the function work hardest (≈ worst case).
    The chosen strategy is reused for the optimized code so both see identical inputs."""
    has_collection = any(t in ("list", "floatlist", "str", "matrix", "dict", "set", "strlist") for t in tags)
    has_int = any(t in ("int", "float") for t in tags)
    has_list = any(t in ("list", "floatlist") for t in tags)
    has_str = "str" in tags
    has_alpha = bool(shapes and any((shapes.get("_alpha%d" % i)) for i, t in enumerate(tags) if t == "str"))
    list_opts = list(LIST_STRATEGIES) if has_list else ["unique"]
    sec_opts = list(SECONDARY_STRATEGIES) if (has_collection and has_int) else ["half"]
    prim_opts = list(PRIMARY_INT_STRATEGIES) if (has_int and not has_collection) else ["n"]
    if has_str:
        str_opts = ["alpha_blocks", "alpha_dyck", "alpha_nested", "alpha_alt", "random", "palindrome", "prime_len"] if has_alpha else ["random", "palindrome", "prime_len", "words"]
    else:
        str_opts = ["random"]
    n = 12 if exp_like else 64
    best, best_t = None, -1.0
    scored = []
    deadline = time.perf_counter() + 0.25
    for lo in list_opts:
        for so in sec_opts:
            for po in prim_opts:
                for sto in str_opts:
                    if time.perf_counter() > deadline:
                        break
                    set_strategy(list=lo, secondary=so, primary=po, str=sto)
                    try:
                        with_deadline(fn, 0.4)(*make_args(tags, n, 1000 + n, shapes))   # probe: skip inputs that explode
                        fn(*make_args(tags, n, 1000 + n, shapes))                      # warm-up so the first candidate is not penalised
                        t = time_call(fn, lambda: make_args(tags, n, 1000 + n, shapes), min_time=0.003, max_reps=150)
                    except (Exception, _Deadline):
                        continue
                    scored.append((t, (lo, so, po, sto)))
                    if t > best_t * 1.05:
                        best, best_t = (lo, so, po, sto), t
    # Small sizes are dominated by per-call overhead (e.g. a window of size 1 makes many cheap calls).
    # Re-time the top candidates at a larger size, where the asymptotic work dominates, and keep the slowest there.
    if not exp_like and len(scored) > 1:
        n2 = 128                      # enough to separate shapes; 256 made cubic inputs cost 0.4s each
        top = [c for _, c in sorted(scored, key=lambda x: -x[0])[:2]]
        best2, best2_t = None, -1.0
        stop2 = time.perf_counter() + 0.25
        for cand in top:
            if time.perf_counter() > stop2:
                break
            set_strategy(list=cand[0], secondary=cand[1], primary=cand[2], str=cand[3])
            try:
                with_deadline(fn, 0.25)(*make_args(tags, n2, 1000 + n2, shapes))
                t2 = time_call(fn, lambda: make_args(tags, n2, 1000 + n2, shapes), min_time=0.003, max_reps=50)
            except (Exception, _Deadline):
                continue
            if t2 > best2_t:
                best2, best2_t = cand, t2
        if best2 is not None:
            best = best2
    if best is None:
        best = ("reversed", "big", "n", "alpha_blocks" if has_alpha else "random")
    set_strategy(list=best[0], secondary=best[1], primary=best[2], str=best[3])
    return {"list": best[0], "secondary": best[1], "primary": best[2], "str": best[3], "complete": time.perf_counter() <= deadline}


def growth_benchmark(ns, fn_name, tags, static_cx, budget=1.2, sizes=None, label="original", start_points=None, shapes=None):
    """Benchmark function at increasing sizes; returns list of {n, t_ms}."""
    fn = _resolve_fn_callable(ns, fn_name)
    if not callable(fn):
        return [], "function not found in namespace"
    tags = probe_signature_prioritized(fn, tags)
    points = list(start_points) if start_points else []
    err = None
    start = time.perf_counter()
    exp_like = static_cx is not None and (static_cx.e or static_cx.fact)
    has_collection = any(t in ("list", "floatlist", "str", "matrix", "dict", "set", "strlist") for t in tags)
    max_n = 60_000 if has_collection else 5_000_000
    if sizes is None:
        n = 4 if exp_like else 32
        planned = None
    else:
        planned = list(sizes)
    idx = 0
    last_t = None
    last_n = None
    guard = 0
    while True:
        guard += 1
        if guard > 40:
            break
        if planned is not None:
            if idx >= len(planned):
                # continue growing after planned sizes if budget allows
                if time.perf_counter() - start > budget * 0.5 or not points:
                    break
                n = _next_size(points, exp_like)
                if n is None or n > max_n:
                    break
            else:
                n = planned[idx]
                idx += 1
        elif points:
            n = _next_size(points, exp_like)
            if n is None or n > max_n:
                break
        # predict cost of this size from previous points
        if len(points) >= 2:
            (n1, t1), (n2, t2) = points[-2], points[-1]
            if t1 > 0 and t2 > t1 and n2 > n1:
                if exp_like or t2 / t1 > 6:
                    # exponential model: ratio per +1
                    r = (t2 / t1) ** (1.0 / max(n2 - n1, 1))
                    pred = t2 * r ** (n - n2)
                else:
                    slope = math.log(t2 / t1) / math.log(n2 / n1)
                    pred = t2 * (n / n2) ** slope
                if pred > 0.15 and planned is None:
                    break          # a point is only worth running if it stays under ~0.3s
                if pred > 0.4:
                    break
        def factory(n=n):
            return make_args(tags, n, 1000 + n, shapes)
        try:
            rem_b = max(0.05, min(0.35, budget - (time.perf_counter() - start)))
            with_deadline(fn, rem_b)(*factory())
            t = time_call(fn, factory)
        except _Deadline:
            if not points and n > 6 and not exp_like:
                exp_like = True
                n = 4
                continue
            break
        except (TypeError, AttributeError, ValueError) as te:
            repaired = probe_signature_prioritized(fn, tags)
            if repaired != tags:
                tags = repaired
                _progress("bench", f"[{label}] Parameter types adapted to {tags}")
                points = []
                idx = 0
                continue
            err = f"{type(te).__name__}: {te} (n={n})"
            break
        except RecursionError:
            err = f"RecursionError at n={n}"
            break
        except Exception as e:  # noqa
            err = f"{type(e).__name__}: {e} (n={n})"
            break
        points.append((n, t))
        _progress("bench", f"[{label}] {fn_name}(n={n}) → {t*1000:.3f} ms", {"which": label, "n": n, "t_ms": t * 1000})
        last_t, last_n = t, n
        if time.perf_counter() - start > budget or t > 0.12:
            if planned is None or idx >= len(planned):
                break
    return points, err


def _next_size(points, exp_like):
    n, t = points[-1]
    if exp_like:
        return n + max(1, n // 4) if t > 0.002 else n + max(2, n // 2)
    if len(points) >= 2:
        (n1, t1), (n2, t2) = points[-2], points[-1]
        if t1 > 0 and t2 / t1 > 6:
            return n2 + max(1, n2 // 3)
    return n * 2


# --------------------------------------------------------------------------
# Differential testing
# --------------------------------------------------------------------------
def _normalize(v):
    try:
        if isinstance(v, float) and math.isnan(v):
            return "nan"
        if isinstance(v, (set, frozenset)):
            return ("set", sorted(map(repr, v)))
        if isinstance(v, dict):
            return ("dict", sorted((repr(k), _normalize(x)) for k, x in v.items()))
        if isinstance(v, (list, tuple)):
            return (type(v).__name__, [_normalize(x) for x in v])
        if hasattr(v, "__iter__") and not isinstance(v, (str, bytes)):
            return ("iter", [_normalize(x) for x in list(v)])
        if isinstance(v, float):
            return ("float", round(v, 9))
        return v
    except Exception:
        return repr(v)




def _short(v, limit=60):
    s = repr(v)
    return s if len(s) < limit else s[:max(10, limit - 3)] + "..."


# ==========================================================================
# v2 correctness + honest measurement layer
# ==========================================================================
import struct

NONDET_MODULES = {"random", "time", "uuid", "secrets", "os"}
NONDET_CALLS = {"input", "open", "id", "urandom", "random", "randint", "randrange", "choice", "shuffle", "time", "uuid1", "uuid4", "token_hex"}
PURE_BUILTINS = {"len", "abs", "min", "max", "int", "str", "range", "float", "bool", "ord", "chr", "round", "sorted", "sum"}
HASH_RULES = {"membership", "shadow_set", "counter", "pairs", "nested_eq", "count_diff"}
HASHSAFE = "all(isinstance(v, (int, str, bytes, bool)) or (isinstance(v, float) and v == v) for v in {var})"
INTSAFE = "all(type(v) is int for v in {var})"
LISTLIKE = "isinstance({var}, (list, tuple, str))"   # set()/Counter()/.count() semantics the rules rely on




def _globals_snapshot(ns):
    """Module globals after a call.  Cache cells owned by the memo rewrite are excluded: a memo
    dict filling in is the intended side effect of that rewrite, not a behavioural difference.
    Every other global is compared, so rules that leak state are still caught."""
    out = {}
    for k, v in list(ns.items()):
        if k.startswith("__") or k in ("js_progress",):
            continue
        if k.endswith("_memo") or k.endswith("_miss") or k.endswith("_cached") or "cache" in k.lower():
            continue
        if isinstance(v, (types.FunctionType, types.ModuleType, type)):
            continue
        try:
            out[k] = ("v", repr(v))
        except Exception:
            out[k] = ("?", type(v).__name__)
    return out








def _nan_pool():
    return float("nan")


# ---- input generation ------------------------------------------------------------
# The pool is adversarial on purpose: empty, singleton, all-equal, duplicates, sorted, reversed,
# negatives, 0, big ints, floats (0.1, -0.0, inf, nan), None, bool, bytes, tuples, nested lists.
# Argument *shapes* are inferred from how the function uses its parameters, and user "test hints"
# are mixed INTO the pool (never replacing it): first test is the hint verbatim, then every 4th.
SHAPE_KEY = "_arg%d"


def _list_for(tag, shape, k, test_idx, rng, cap=None):
    """ordered pool of adversarial list contents"""
    k = min(k, cap) if cap else k
    mode = test_idx % 15
    if tag == "strlist":
        if mode == 0:
            items = []
        elif mode == 1:
            items = [""]
        elif mode == 2:
            items = ["a"] * k
        elif mode == 3:
            items = ["ab", "ba", "ab", "a", "b"][:max(1, k)]
        elif mode == 4:
            items = [f"w{i}" for i in range(k, 0, -1)]
        elif mode == 5:
            items = [f"w{i}" for i in range(k)]
        elif mode == 6:
            items = ["hello", "world", "apple", "banana", "pear"][:max(1, k)]
        elif mode == 12:
            items = ["a", 1, None][:max(0, k)]
        else:
            items = ["".join(rng.choice("abcdef ") for _ in range(rng.randint(0, 5))).strip() for _ in range(k)]
        return items
    if tag == "floatlist":
        if mode == 0:
            items = []
        elif mode == 1:
            items = [0.0]
        elif mode == 2:
            items = [0.5] * k
        elif mode == 3:
            items = [-0.0, 0.0, 1.5, -1.5][:max(1, k)]
        elif mode == 4:
            items = [float(i) + 0.25 for i in range(k, 0, -1)]
        elif mode == 5:
            items = [float(i) * 0.5 for i in range(k)]
        elif mode == 8:
            items = [0.1, -0.0, float("inf"), float("nan"), 1e12][:max(1, k)]
        elif mode == 13:
            items = [0.1] * max(10, k)
        else:
            items = [round(rng.uniform(-5.0, 8.0), 3) for _ in range(k)]
        return items
    if mode == 0:
        items = []
    elif mode == 1:
        items = [0]
    elif mode == 2:
        items = [0] * k
    elif mode == 3:
        items = [1] * k
    elif mode == 4:
        items = list(range(k, 0, -1))
    elif mode == 5:
        items = list(range(k))
    elif mode == 6:
        items = [-1 - i for i in range(k)]
    elif mode == 7:
        items = [2 ** 64, -(2 ** 64), 0, 1, -1] + [2 ** 64] * max(0, k - 5)
    elif mode == 8:
        items = [0.1, -0.0, float("inf"), float("nan"), 1e308] + [0.1] * max(0, k - 5)
    elif mode == 9:
        items = [True, False, 1, 0] + [True] * max(0, k - 4)
    elif mode == 10:
        items = [(1,), (2,), (1,)] + [(1,)] * max(0, k - 3)
    elif mode == 11:
        items = [[1], [2], [1]] + [[1]] * max(0, k - 3)
    elif mode == 12:
        items = [1, "1", 1.0, None, b"x"][:max(0, k)]
    elif mode == 13:
        items = [0.1] * max(10, k)
    else:
        items = [rng.randint(-3, 6) for _ in range(k)]
    items = items[:k] if (k and mode != 13) else (items if mode in (0, 13) else [])
    if shape == "pairs":
        return [[items[i], items[(i + 1) % len(items)]] for i in range(len(items))] if items else []
    if shape == "matrix" or tag == "matrix":
        if not items:
            return []
        m = max(1, min(4, len(items)))
        return [[items[(r + c) % len(items)] for c in range(m)] for r in range(m)]
    return items


def make_graph(k, rng, dense=False):
    """graph = dict node -> list of neighbours.  Every node is a key; every neighbour id is < node count."""
    k = max(1, k)
    nodes = list(range(k))
    g = {}
    for u in nodes:
        if dense:
            g[u] = [v for v in nodes if v != u]
        else:
            deg = rng.randint(0, min(3, k - 1))
            g[u] = rng.sample(nodes, deg) if k > 1 else []
    return g


def _mutate_seed_value(val, rng, mut_idx):
    if isinstance(val, (list, tuple)) and val:
        is_tup = isinstance(val, tuple)
        out = list(val)
        if isinstance(out[0], int) and not isinstance(out[0], bool):
            j = rng.randrange(len(out))
            out[j] = out[j] + rng.randint(-5, 9)
            if len(out) == 2 and isinstance(out[1], int) and val[0] <= val[1] and out[0] > out[1]:
                out[0], out[1] = out[1], out[0]
        elif mut_idx % 2 == 0:
            out = out + out[:max(1, len(out) // 2)]
        else:
            out = list(reversed(out))
        return tuple(out) if is_tup else out
    if isinstance(val, int) and not isinstance(val, bool):
        return val + rng.randint(-2, 2)
    if isinstance(val, str):
        m = mut_idx % 6
        if any(ch.isdigit() for ch in val) and any(not ch.isalnum() for ch in val) and m < 5:
            import re as _re
            spans = [mt.span() for mt in _re.finditer(r"\d+", val)]
            if spans:
                s0, s1 = spans[mut_idx % len(spans)]
                return val[:s0] + str(rng.randint(1, 25)) + val[s1:]
        if m == 0:
            return val + val
        if m == 1:
            return val[::-1]
        if m == 2 and val:
            return val[:1] + val + val[-1:]
        if m == 3 and val:
            return val[:-1]
        if m == 4:
            return val + "x"
        if val and len(set(val)) >= 2:
            chars = list(val)
            j = rng.randrange(len(chars))
            alt = [c for c in sorted(set(val)) if c != chars[j]]
            chars[j] = alt[0]
            return "".join(chars)
        return val + (val[:1] or "a")
    return val


def _domain_str_for(alpha, n, test_idx, rng):
    """Adversarial + valid strings built from an AST-extracted character alphabet."""
    general = ["", "a", "aa", "ab", "aba", "racecar", "A man, a plan, a canal: Panama", None,
               "élan", "日本語日", "12321", "hello world", " a ", "   ", "No 'x' in Nixon"]
    if not alpha or test_idx % 5 == 0:
        return general[(test_idx // 5 if alpha else test_idx) % len(general)]
    k = max(1, min(8, n if n > 0 else (test_idx % 6 + 1)))
    if len(alpha) == 1:
        c0 = alpha[0]
        opts = ["", c0, c0 * k, c0 * k + "x", "x" + c0 * k]
        return opts[test_idx % len(opts)]
    c0, c1 = alpha[0], alpha[1]
    slot = test_idx % 12
    if slot == 0:
        return ""
    if slot == 1:
        return alpha[(test_idx // 12) % len(alpha)]
    if slot == 2:
        return c0 + c1
    if slot == 3:
        return c1 + c0
    if slot == 4:
        return (c0 + c1) * k
    if slot == 5:
        return c0 * k + c1 * k
    if slot == 6:
        return c0 + (c0 + c1) * k + c1
    if slot == 7:
        return (c0 + c1) * k + c1 + c0 + (c0 + c1) * max(1, k - 1)
    if slot == 8:
        return (c0 + c1) * k + c0
    if slot == 9:
        return c0 * (k + 1) + c1 * max(0, k - 1)
    if slot == 10:
        return c0 * k + "x" + c1 * max(0, k - 1)
    return "".join(rng.choice(alpha) for _ in range(max(1, min(12, 2 * k))))


def make_small_args(tags, seed, test_idx=0, int_cap=None, hints=None, shapes=None, fn_name=None):
    """One test input.  Hints ADD to the pool: test 0 is the first hint verbatim, then every 4th test
    is a lightly mutated seed; harvested doctest/call seeds supplement when hints are absent."""
    rng = random.Random(seed)
    hint_seeds = parse_hint_calls(hints, fn_name, len(tags)) if (fn_name and hints) else []
    doc_seeds = list((shapes or {}).get("_seeds") or [])
    seeds = hint_seeds + [s for s in doc_seeds if s not in hint_seeds]
    if hint_seeds and test_idx == 0:
        return copy.deepcopy(hint_seeds[0])
    if not hint_seeds and doc_seeds and test_idx < min(len(doc_seeds), 6):
        return copy.deepcopy(doc_seeds[test_idx])
    if seeds and test_idx > 0 and test_idx % 2 == 0:
        mut_idx = test_idx // 2
        base = copy.deepcopy(seeds[mut_idx % len(seeds)])
        try:
            i = rng.randrange(len(base))
            base[i] = _mutate_seed_value(base[i], rng, mut_idx)
        except Exception:
            pass
        return base
    sizes = [0, 1, 2, 3, 4, 5, 6, 8]
    n = sizes[test_idx % len(sizes)] + (test_idx // len(sizes)) % 4
    if int_cap:
        n = min(n, max(0, int_cap // 4))
    out = []
    caps = [1, 10, 100, 0, -1, -7, 5, 2, 3]
    graph = None
    # graphs are generated before their node parameters so `adj[s]` is a valid key on every test
    graph_by_arg = {}
    for i, t in enumerate(tags):
        if t == "dict" and (shapes or {}).get(SHAPE_KEY % i) in ("dictlists", "pairsdict"):
            graph_by_arg[i] = make_graph(max(1, n), rng, dense=(test_idx % 3 == 0))
    for i, t in enumerate(tags):
        shape = (shapes or {}).get(SHAPE_KEY % i)
        if shape == "node" and graph is not None:
            out.append(list(graph)[test_idx % len(graph)])
            continue
        if t == "int":
            # A node id that indexes a graph argument must be one of its keys, or nearly every run
            # is a KeyError (a "both raised" run, which does not count as a normal run).
            if graph is not None and test_idx % 5 != 4:
                out.append(list(graph)[test_idx % len(graph)])
                continue
            if shape == "exp_int":
                exp_vals = [0, 1, 2, 3, 4, 5, -1, 1.1]
                out.append(exp_vals[(test_idx + i) % len(exp_vals)])
                continue
            if (int_cap is None or int_cap > 10) and test_idx in (37 + i * 3, 73 + i * 3):
                out.append(1.1)
                continue
            if int_cap is not None and int_cap <= 10:
                vals = list(range(1, int_cap + 1)) + [0, -1, -2]
            else:
                vals = caps + [2 ** 64, -(2 ** 64), 2 ** 31]
            v = vals[test_idx % len(vals)]
            if int_cap is not None and isinstance(v, int) and not isinstance(v, bool) and v > int_cap:
                # the cap MEANS it: a value known to be too slow for this function is replaced by an
                # in-cap value (deterministic rotation), never emitted again
                v = test_idx % (int_cap + 1)
            out.append(v)
        elif t == "float":
            out.append([0.1, -0.0, float("inf"), float("-inf"), float("nan"), 3.5, 0.0, -2.0][test_idx % 8])
        elif t == "bool":
            out.append(bool(test_idx % 2))
        elif t == "str":
            out.append(_domain_str_for((shapes or {}).get("_alpha%d" % i), n, test_idx, rng))
        elif t == "bytes":
            out.append([b"", b"abc", b"\x00\x01"][test_idx % 3])
        elif t == "any":
            out.append(None if test_idx % 7 == 0 else test_idx)
        elif t == "dict":
            if shape == "dictlists":
                graph = graph_by_arg.get(i) or make_graph(max(1, n), rng, dense=(test_idx % 3 == 0))
                graph_by_arg[i] = graph
                out.append(graph)
            elif shape == "pairsdict":
                out.append({u: [rng.randint(-2, 4), rng.randint(-2, 4)] for u in range(max(1, n))})
            else:
                out.append({i: rng.randint(0, 9) for i in range(n)})
        elif t == "set":
            out.append(set(rng.randint(0, 5) for _ in range(n)))
        else:
            out.append(_list_for(t, shape, n, test_idx, rng, int_cap))
    return out


# ---- argument shapes ---------------------------------------------------------------
def _usage_tag(fn, p):
    """Type tag for parameter p from how it is used (graph before generic subscripting)."""
    subscripted = double_sub = arith = iterated = mutated_seq = False
    str_methods = {"lower", "upper", "split", "join", "strip", "isalpha", "isdigit", "replace", "startswith", "endswith", "isalnum", "isspace"}
    list_methods = {"append", "sort", "pop", "extend", "insert", "index", "count", "remove"}
    dict_methods = {"items", "keys", "values", "get"}
    plural_str_names = {"words", "strs", "strings", "lines", "tokens", "names", "sentences"}

    str_vars = set()
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            if isinstance(n.value, ast.Constant) and isinstance(n.value.value, str):
                str_vars.add(n.targets[0].id)
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Subscript) and is_name(t.value, p) for t in n.targets):
            mutated_seq = True

    elem_targets = set()
    nested_elem_iter = False
    str_elem_use = False
    graph_sub_hint = False
    for n in ast.walk(fn):
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Subscript) and is_name(n.value.value, p):
            double_sub = True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_name(n.func.value, p):
            if n.func.attr in str_methods:
                return "str"
            if n.func.attr in list_methods:
                if n.func.attr in ("append", "sort", "pop", "extend", "insert", "remove"):
                    mutated_seq = True
                return "list"
            if n.func.attr in dict_methods:
                return "dict"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Subscript) and is_name(n.func.value.value, p) \
                and n.func.attr in ("append", "add", "extend"):
            graph_sub_hint = True              # adj[u].append(v)  -> graph (unless double_sub proves 2D matrix)
        if isinstance(n, ast.For) and isinstance(n.iter, ast.Subscript) and is_name(n.iter.value, p) and not isinstance(n.iter.slice, ast.Slice):
            if not is_const_int(n.iter.slice):
                graph_sub_hint = True          # for v in adj[u]   -> graph
        if isinstance(n, ast.Call) and is_name(n.func, "len") and n.args and isinstance(n.args[0], ast.Subscript) and is_name(n.args[0].value, p):
            if not is_const_int(n.args[0].slice):
                graph_sub_hint = True          # len(adj[u]) (NOT `len(m[0])`, which is matrix column count!)
        if isinstance(n, ast.Subscript) and is_name(n.value, p):
            subscripted = True
        if isinstance(n, ast.Call) and is_name(n.func, "len") and n.args and is_name(n.args[0], p):
            iterated = True
        if isinstance(n, ast.For) and is_name(n.iter, p):
            iterated = True
            if isinstance(n.target, ast.Name):
                sub_nm = n.target.id
                elem_targets.add(sub_nm)
                for inner in ast.walk(ast.Module(body=n.body, type_ignores=[])):
                    if isinstance(inner, ast.For) and is_name(inner.iter, sub_nm):
                        nested_elem_iter = True
                    elif isinstance(inner, ast.comprehension) and is_name(inner.iter, sub_nm):
                        nested_elem_iter = True
                    elif isinstance(inner, ast.Call) and call_name(inner) in ("sum", "max", "min") and inner.args and is_name(inner.args[0], sub_nm):
                        nested_elem_iter = True
        if isinstance(n, ast.Call) and call_name(n) == ".from_iterable" and n.args and is_name(n.args[0], p):
            nested_elem_iter = True
        if isinstance(n, ast.comprehension) and is_name(n.iter, p):
            iterated = True
            if isinstance(n.target, ast.Name):
                elem_targets.add(n.target.id)
        if isinstance(n, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) and is_name(cmp, p) for op, cmp in zip(n.ops, n.comparators)):
            iterated = True
        if isinstance(n, ast.Call) and is_name(n.func, "range") and any(is_name(a, p) for a in n.args):
            arith = True
        if isinstance(n, ast.BinOp) and (is_name(n.left, p) or is_name(n.right, p)) and isinstance(n.op, (ast.Mod, ast.FloorDiv, ast.Pow, ast.Sub, ast.Mult)):
            arith = True
        if isinstance(n, ast.Compare) and is_name(n.left, p) and all(is_const_int(c) for c in n.comparators):
            arith = True

    if elem_targets and not mutated_seq:
        for n in ast.walk(fn):
            if isinstance(n, ast.Call) and is_name(n.func, "ord") and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id in elem_targets:
                str_elem_use = True
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                    and n.func.value.id in elem_targets and n.func.attr in str_methods:
                str_elem_use = True
            elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                nms = node_names(n)
                if (nms & elem_targets) and ((nms & str_vars) or (isinstance(n.left, ast.Constant) and isinstance(n.left.value, str)) or (isinstance(n.right, ast.Constant) and isinstance(n.right.value, str))):
                    str_elem_use = True
            elif isinstance(n, ast.AugAssign) and isinstance(n.op, ast.Add) and isinstance(n.target, ast.Name) and n.target.id in str_vars:
                if node_names(n.value) & elem_targets:
                    str_elem_use = True
            elif isinstance(n, ast.Compare):
                ops_all = [n.left] + list(n.comparators)
                if any(isinstance(x, ast.Name) and x.id in elem_targets for x in ops_all) and any(
                        isinstance(x, ast.Constant) and isinstance(x.value, str) for x in ops_all):
                    str_elem_use = True

    if double_sub or (nested_elem_iter and not str_elem_use and p.lower() not in plural_str_names):
        return "matrix"
    if graph_sub_hint:
        return "dict"
    if str_elem_use and not mutated_seq:
        return "strlist" if p.lower() in plural_str_names else "str"
    if subscripted or iterated:
        if not mutated_seq:
            lp_nm = p.lower()
            if lp_nm in plural_str_names:
                return "strlist"
            if lp_nm in STR_NAMES or "str" in lp_nm or "text" in lp_nm or "word" in lp_nm:
                return "str"
        return "list"
    if arith:
        return "int"
    return None


def shape_hints(fn):
    """Per-argument shape refinements used by the generator: matrix / pairs / dictlists / pairsdict / exp_int."""
    params = [a.arg for a in _effective_fn_args(fn)]
    shapes = {p: None for p in params}
    plural_str_names = {"words", "strs", "strings", "lines", "tokens", "names", "sentences"}
    for n in ast.walk(fn):
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Pow, ast.LShift)):
            for rnm in node_names(n.right):
                if rnm in shapes and shapes[rnm] is None:
                    shapes[rnm] = "exp_int"
        if isinstance(n, ast.Call) and call_name(n) in (
            "pow", "factorial", ".factorial", "comb", ".comb", "perm", ".perm",
            "combinations", ".combinations", "combinations_with_replacement", ".combinations_with_replacement",
            "permutations", ".permutations", "product", ".product",
        ):
            cn_s = call_name(n).lstrip(".")
            exp_nodes = []
            if cn_s in ("pow", "combinations", "combinations_with_replacement") and len(n.args) >= 2:
                exp_nodes.append(n.args[1])
            elif cn_s == "permutations":
                exp_nodes.extend(n.args)
            elif cn_s == "product":
                exp_nodes.extend(kw.value for kw in n.keywords if kw.arg == "repeat")
            elif n.args:
                exp_nodes.append(n.args[0])
            for exp_arg in exp_nodes:
                for rnm in node_names(exp_arg):
                    if rnm in shapes and shapes[rnm] is None:
                        shapes[rnm] = "exp_int"
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Subscript) and is_name(n.value.value) and n.value.value.id in shapes:
            shapes[n.value.value.id] = "matrix"
        if isinstance(n, ast.For) and isinstance(n.iter, ast.Name) and n.iter.id in shapes and n.iter.id.lower() not in plural_str_names:
            if isinstance(n.target, ast.Tuple) and len(n.target.elts) == 2:
                shapes[n.iter.id] = "pairs"
            elif isinstance(n.target, ast.Name):
                sub_nm = n.target.id
                if any((isinstance(inner, ast.For) and is_name(inner.iter, sub_nm))
                       or (isinstance(inner, ast.comprehension) and is_name(inner.iter, sub_nm))
                       or (isinstance(inner, ast.Call) and call_name(inner) in ("sum", "max", "min") and inner.args and is_name(inner.args[0], sub_nm))
                       for inner in ast.walk(ast.Module(body=n.body, type_ignores=[]))):
                    shapes[n.iter.id] = "matrix"
        if isinstance(n, ast.Call) and call_name(n) == ".from_iterable" and n.args and isinstance(n.args[0], ast.Name) and n.args[0].id in shapes and n.args[0].id.lower() not in plural_str_names:
            shapes[n.args[0].id] = "matrix"
        if isinstance(n, ast.For) and isinstance(n.iter, ast.Subscript) and is_name(n.iter.value) and n.iter.value.id in shapes \
                and isinstance(n.target, ast.Tuple):
            shapes[n.iter.value.id] = "pairsdict"
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Subscript) \
                and is_name(n.func.value.value) and n.func.value.value.id in shapes and n.func.attr in ("append", "add", "extend"):
            shapes[n.func.value.value.id] = "dictlists"

    # Detect pure digit/bit-manipulation int parameters (`while n > 0: ... n //= 10` / `n >>= 1` / `for c in str(n)`),
    # never used as a linear loop bound, repetition count, subscript, or recursive argument.
    has_recursion = any(isinstance(n, ast.Call) and is_name(n.func, fn.name) for n in ast.walk(fn))
    if not has_recursion and len(params) == 1:
        p = params[0]
        if shapes.get(p) is None:
            aliases = {p}
            for st in ast.walk(fn):
                if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                    v = st.value
                    if (isinstance(v, ast.Name) and v.id in aliases) or (
                        isinstance(v, ast.Call) and is_name(v.func, "abs") and len(v.args) == 1
                        and isinstance(v.args[0], ast.Name) and v.args[0].id in aliases
                    ):
                        aliases.add(st.targets[0].id)
            bad_mag = False
            digit_use = False
            for n in ast.walk(fn):
                if isinstance(n, ast.Call) and is_name(n.func, "range"):
                    if node_names(n) & aliases:
                        bad_mag = True
                        break
                if isinstance(n, ast.For):
                    # Allow `for c in str(n)` / `bin(n)` / `hex(n)` / `oct(n)` only
                    it = n.iter
                    if isinstance(it, ast.Call) and call_name(it) in ("str", "bin", "hex", "oct") and len(it.args) == 1 and (node_names(it.args[0]) & aliases):
                        digit_use = True
                    elif node_names(it) & aliases:
                        bad_mag = True
                        break
                if isinstance(n, ast.comprehension):
                    it = n.iter
                    if isinstance(it, ast.Call) and call_name(it) in ("str", "bin", "hex", "oct") and len(it.args) == 1 and (node_names(it.args[0]) & aliases):
                        digit_use = True
                    elif node_names(it) & aliases:
                        bad_mag = True
                        break
                if isinstance(n, ast.Subscript) and not isinstance(n.value, ast.Call):
                    if (node_names(n.slice) & aliases) or (isinstance(n.value, ast.Name) and n.value.id in aliases):
                        bad_mag = True
                        break
                if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Pow, ast.LShift)) and (node_names(n.right) & aliases):
                    bad_mag = True
                    break
                if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
                    if isinstance(n.left, (ast.List, ast.Tuple, ast.Constant)) and isinstance(n.right, ast.Name) and n.right.id in aliases:
                        if not is_const_int(n.left):
                            bad_mag = True
                            break
                    if isinstance(n.right, (ast.List, ast.Tuple, ast.Constant)) and isinstance(n.left, ast.Name) and n.left.id in aliases:
                        if not is_const_int(n.right):
                            bad_mag = True
                            break
                if isinstance(n, ast.Call) and call_name(n) == "map" and len(n.args) >= 2:
                    a1 = n.args[1]
                    if isinstance(a1, ast.Call) and call_name(a1) in ("str", "bin", "hex", "oct") and len(a1.args) == 1 and (node_names(a1.args[0]) & aliases):
                        digit_use = True
                if isinstance(n, ast.While):
                    w_shrink = False
                    w_linear = False
                    for sub in ast.walk(ast.Module(body=n.body, type_ignores=[])):
                        if isinstance(sub, ast.AugAssign) and isinstance(sub.target, ast.Name):
                            if sub.target.id in aliases:
                                if isinstance(sub.op, (ast.FloorDiv, ast.RShift, ast.BitAnd)):
                                    w_shrink = True
                                else:
                                    w_linear = True
                            elif (node_names( n.test ) & aliases) and isinstance(sub.op, (ast.LShift, ast.Mult)) and is_const_int(sub.value) and sub.value.value >= 2:
                                w_shrink = True
                        elif isinstance(sub, ast.Assign) and len(sub.targets) == 1 and isinstance(sub.targets[0], ast.Name) and sub.targets[0].id in aliases:
                            v = sub.value
                            if isinstance(v, ast.BinOp) and isinstance(v.left, ast.Name) and v.left.id == sub.targets[0].id and isinstance(v.op, (ast.FloorDiv, ast.RShift, ast.BitAnd)):
                                w_shrink = True
                            else:
                                w_linear = True
                    if w_shrink and not w_linear:
                        digit_use = True
                    elif node_names(n.test) & aliases:
                        bad_mag = True
                        break
            if digit_use and not bad_mag:
                shapes[p] = "digit_int"
    return shapes


def shape_map(fn, tags=None, source_tree=None):
    """{SHAPE_KEY % index: shape} for both generators (differential tests AND benchmarks).

    Shapes come from structure, not names:
      * `x[i][j]`            -> matrix
      * `for l, r in xs`      -> pairs
      * `adj[u].append(...)`  -> dictlists (graph: node -> in-range neighbours)
      * `adj[s]` / element flow -> node (a scalar that must be one of the graph's keys)
    Names are never consulted for shapes."""
    hints = shape_hints(fn)
    params = _effective_fn_args(fn)
    out = {SHAPE_KEY % i: hints.get(a.arg) for i, a in enumerate(params)}
    # a dict-typed parameter indexed by a parameter (or with in-range neighbour lists) is a graph
    for i, a in enumerate(params):
        if out[SHAPE_KEY % i] is None and _usage_tag(fn, a.arg) == "dict" and (tags is None or tags[i] == "dict"):
            out[SHAPE_KEY % i] = "dictlists"
    graph_params = [a.arg for i, a in enumerate(params) if out[SHAPE_KEY % i] == "dictlists"]
    if graph_params:
        reachable = set()
        for node in ast.walk(fn):
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in graph_params:
                sl = node.slice
                for e in (list(sl.elts) if isinstance(sl, (ast.Tuple, ast.List)) else ([sl] if isinstance(sl, ast.Name) else [])):
                    if isinstance(e, ast.Name):
                        reachable.add(e.id)

        # `u = q.pop(0)` (u came from q) and `q = [s]` (q came from s): a reachable name makes
        # the names its own assignment reads reachable. Only element-preserving forms propagate.
        def add_from_value(value, hop):
            added = False
            for n in ast.walk(value):
                if isinstance(n, ast.Name) and n.id not in reachable and n.id != hop:
                    reachable.add(n.id)
                    added = True
            return added

        for _ in range(8):
            grew = False
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    tgt = node.targets[0].id
                    if tgt in reachable and add_from_value(node.value, tgt):
                        grew = True
                elif isinstance(node, ast.For):
                    it = node.iter
                    it_is_graph = isinstance(it, ast.Subscript) and isinstance(it.value, ast.Name) and it.value.id in graph_params
                    if it_is_graph or any(isinstance(n, ast.Name) and n.id in reachable for n in ast.walk(it)):
                        for t in ast.walk(node.target):
                            if isinstance(t, ast.Name) and t.id not in reachable:
                                reachable.add(t.id)
                                grew = True
                elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("append", "add") \
                        and isinstance(node.func.value, ast.Name) and node.func.value.id in reachable:
                    for e in node.args:
                        if isinstance(e, ast.Name) and e.id not in reachable:
                            reachable.add(e.id)
                            grew = True
            if not grew:
                break
        for i, a in enumerate(params):
            if a.arg in reachable and out[SHAPE_KEY % i] is None:
                out[SHAPE_KEY % i] = "node"
    alphabets = extract_param_alphabets(fn)
    for i, alpha in alphabets.items():
        if alpha:
            out["_alpha%d" % i] = alpha
    seeds = extract_docstring_calls(fn)
    if source_tree is not None:
        for s in extract_module_calls(source_tree, fn.name, len(params)):
            if s not in seeds:
                seeds.append(s)
    if seeds:
        out["_seeds"] = seeds
    return out


def _add_alpha_chars(acc, s):
    if isinstance(s, str) and 1 <= len(s) <= 12:
        for ch in s:
            if ch not in acc and len(acc) < 16:
                acc.append(ch)


def _collect_str_consts(node, acc):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        _add_alpha_chars(acc, node.value)
    elif isinstance(node, (ast.Tuple, ast.List, ast.Set)):
        for e in node.elts:
            if isinstance(e, ast.Constant) and isinstance(e.value, str):
                _add_alpha_chars(acc, e.value)


def extract_param_alphabets(fn):
    """Extract per-parameter character alphabets from AST comparisons, memberships, dict tables, and str methods."""
    params = [a.arg for a in _effective_fn_args(fn)]
    if not params:
        return {}
    # Map local aliases `s = param` and element variables `for ch in param:` / `ch = param[i]`
    seq_owner = {p: idx for idx, p in enumerate(params)}
    elem_owner = {}
    dict_chars = {}
    for n in ast.walk(fn):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            tgt = n.targets[0].id
            v = n.value
            if isinstance(v, ast.Name) and v.id in seq_owner and tgt not in seq_owner:
                seq_owner[tgt] = seq_owner[v.id]
            elif isinstance(v, ast.Subscript) and isinstance(v.value, ast.Name) and v.value.id in seq_owner and not isinstance(v.slice, ast.Slice):
                elem_owner[tgt] = seq_owner[v.value.id]
            elif isinstance(v, ast.Dict):
                dc = []
                for k, val in zip(v.keys, v.values):
                    if k is not None:
                        _collect_str_consts(k, dc)
                    if val is not None:
                        _collect_str_consts(val, dc)
                if dc:
                    dict_chars[tgt] = "".join(dc)
        elif isinstance(n, ast.For):
            it = n.iter
            if isinstance(it, ast.Name) and it.id in seq_owner and isinstance(n.target, ast.Name):
                elem_owner[n.target.id] = seq_owner[it.id]
            elif isinstance(it, ast.Call) and is_name(it.func, "enumerate") and len(it.args) >= 1 and isinstance(it.args[0], ast.Name) \
                    and it.args[0].id in seq_owner and isinstance(n.target, ast.Tuple) and len(n.target.elts) == 2 and isinstance(n.target.elts[1], ast.Name):
                elem_owner[n.target.elts[1].id] = seq_owner[it.args[0].id]

    def _elem_param_idx(expr):
        if isinstance(expr, ast.Name) and expr.id in elem_owner:
            return elem_owner[expr.id]
        if isinstance(expr, ast.Subscript) and isinstance(expr.value, ast.Name) and expr.value.id in seq_owner and not isinstance(expr.slice, ast.Slice):
            return seq_owner[expr.value.id]
        return None

    alphas = {idx: [] for idx in range(len(params))}
    for n in ast.walk(fn):
        if isinstance(n, ast.Compare):
            operands = [n.left] + list(n.comparators)
            for a, b in zip(operands, operands[1:]):
                pa, pb = _elem_param_idx(a), _elem_param_idx(b)
                if pa is not None:
                    _collect_str_consts(b, alphas[pa])
                    if isinstance(b, ast.Name) and b.id in dict_chars:
                        _add_alpha_chars(alphas[pa], dict_chars[b.id])
                if pb is not None:
                    _collect_str_consts(a, alphas[pb])
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            recv = n.func.value
            if isinstance(recv, ast.Name) and recv.id in seq_owner and n.func.attr in (
                    "count", "find", "rfind", "index", "rindex", "strip", "lstrip", "rstrip", "startswith", "endswith", "replace"):
                if n.args:
                    _collect_str_consts(n.args[0], alphas[seq_owner[recv.id]])
            elif isinstance(recv, ast.Name) and recv.id in dict_chars and n.func.attr == "get" and n.args:
                pe = _elem_param_idx(n.args[0])
                if pe is not None:
                    _add_alpha_chars(alphas[pe], dict_chars[recv.id])
        elif isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id in dict_chars:
            pe = _elem_param_idx(n.slice)
            if pe is not None:
                _add_alpha_chars(alphas[pe], dict_chars[n.value.id])
    _bpair = {"(": "()", ")": "()", "[": "[]", "]": "[]", "{": "{}", "}": "{}", "<": "<>", ">": "<>"}
    out_alphas = {}
    for idx, chars in alphas.items():
        if not chars:
            continue
        s_al = "".join(chars)
        if len(s_al) == 1 and s_al in _bpair:
            s_al = _bpair[s_al]
        out_alphas[idx] = s_al
    return out_alphas


def extract_docstring_calls(fn):
    """Harvest `>>> fn(...)` doctest calls AND inline `fn(...)` example calls from `fn`'s docstring as seed inputs."""
    doc = ast.get_docstring(fn)
    if not doc:
        return []
    arity = len(_effective_fn_args(fn))
    snippets = []
    cur = []
    for line in doc.splitlines():
        s = line.lstrip()
        if s.startswith(">>>"):
            if cur:
                snippets.append("\n".join(cur))
            cur = [s[3:].lstrip()]
        elif s.startswith("...") and cur:
            cur.append(s[3:].lstrip())
        elif cur:
            snippets.append("\n".join(cur))
            cur = []
    if cur:
        snippets.append("\n".join(cur))
    # Also scan inline `fn_name(...)` example expressions (e.g. `simplify("1/5", "5/1") = True`)
    needle = fn.name + "("
    pos = 0
    while True:
        idx = doc.find(needle, pos)
        if idx == -1:
            break
        if idx > 0 and (doc[idx - 1].isalnum() or doc[idx - 1] == "_"):
            pos = idx + len(needle)
            continue
        p = idx + len(needle)
        depth = 1
        quote = None
        esc = False
        while p < len(doc) and depth > 0:
            ch = doc[p]
            if quote is not None:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == quote:
                    quote = None
            else:
                if ch in ("'", '"'):
                    quote = ch
                elif ch in "([{":
                    depth += 1
                elif ch in ")]}":
                    depth -= 1
            p += 1
        if depth == 0:
            snippets.append(doc[idx:p])
        pos = idx + len(needle)
    out = []
    for snip in snippets:
        for args in parse_hint_calls(snip, fn.name, arity):
            if args not in out:
                out.append(args)
    return out


def extract_module_calls(tree, fn_name, arity):
    """Harvest literal top-level / assert call arguments for `fn_name` from `tree`."""
    out = []
    if tree is None:
        return out
    for s in getattr(tree, "body", []):
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for n in ast.walk(s):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == fn_name and len(n.args) == arity and not n.keywords:
                vals = []
                ok = True
                for a in n.args:
                    ok_a, v = _eval_call_arg(a)
                    if not ok_a:
                        ok = False
                        break
                    vals.append(v)
                if ok and vals not in out:
                    out.append(vals)
    return out


def parse_hint_calls(hints, fn_name, arity):
    """`f([1,2], 3)` lines pasted by the user -> list of argument lists."""
    out = []
    if not hints:
        return out
    try:
        tree = ast.parse(hints)
    except SyntaxError:
        return out
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == fn_name and len(n.args) == arity and not n.keywords:
            vals = []
            ok = True
            for a in n.args:
                ok_a, v = _eval_call_arg(a)
                if not ok_a:
                    ok = False
                    break
                vals.append(v)
            if ok:
                out.append(vals)
    return out


# ---- strict equality -----------------------------------------------------------------
def strict_equal(a, b):
    """same type and same value.  Floats bit-exact, NaN == NaN, -0.0 != 0.0, 1 != True.  Containers recursive."""
    if type(a) is not type(b):
        return False
    if isinstance(a, float):
        if a != a and b != b:
            return True
        return struct.pack(">d", a) == struct.pack(">d", b)
    if isinstance(a, (int, str, bytes, bool, type(None), complex)):
        return a == b
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(strict_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (set, frozenset)):
        if len(a) != len(b):
            return False
        rest = list(b)
        for x in a:
            for i, y in enumerate(rest):
                if strict_equal(x, y):
                    rest.pop(i)
                    break
            else:
                return False
        return True
    if isinstance(a, dict):
        if len(a) != len(b):
            return False
        ka, kb = list(a), list(b)
        used = [False] * len(kb)
        for k in ka:
            for j, k2 in enumerate(kb):
                if not used[j] and strict_equal(k, k2) and strict_equal(a[k], b[k2]):
                    used[j] = True
                    break
            else:
                return False
        return True
    try:
        return type(a) is type(b) and a == b
    except Exception:
        return False


def _strict_returns(a, b):
    """Return values must match strictly.  No loose fallback: [0.0] is NOT [0]."""
    return strict_equal(a, b)






def static_nondeterminism(scope):
    for n in ast.walk(scope):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] in NONDET_MODULES:
                    return a.name
        if isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] in NONDET_MODULES:
            return n.module
        if isinstance(n, ast.Call):
            fn = n.func
            if isinstance(fn, ast.Name) and fn.id in NONDET_CALLS:
                return fn.id + "()"
            if isinstance(fn, ast.Attribute) and fn.attr in NONDET_CALLS:
                return "." + fn.attr + "()"
            if isinstance(fn, ast.Attribute) and isinstance(fn.value, ast.Name) and fn.value.id in NONDET_MODULES:
                return f"{fn.value.id}.{fn.attr}"
    return None


def purity_problem(fn, memo=False, tags=None):
    """Reason the function is not safe to rewrite (None if pure)."""
    for n in ast.walk(fn):
        if isinstance(n, (ast.Global, ast.Nonlocal)):
            return "writes global"
        if isinstance(n, ast.Call):
            if isinstance(n.func, ast.Name) and n.func.id in ("print", "input", "open", "exec", "eval", "compile", "id"):
                return f"calls {n.func.id}()"
            if isinstance(n.func, ast.Attribute) and n.func.attr in ("write", "writelines", "read", "readline", "flush"):
                return f"does I/O ({n.func.attr})"
            nd = static_nondeterminism(ast.Module(body=[n], type_ignores=[]))
            if nd:
                return f"calls non-deterministic {nd}"
    for n in ast.walk(fn):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "random":
            return "calls random()"
    if memo:
        # unhashable evidence (structural or inferred-type), never parameter NAME guessing:
        # an int named `a` must memoize; a list named `x` must not.
        eff_args = _effective_fn_args(fn)
        tagmap = {}
        if tags:
            for a, t in zip(eff_args, tags):
                tagmap[a.arg] = t
        for a in eff_args:
            if tagmap.get(a.arg) in ("list", "floatlist", "matrix", "dict", "set", "strlist", "dictlists", "pairsdict"):
                return f"unhashable arg {a.arg}"
            if any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == a.arg for n in ast.walk(fn)):
                return f"unhashable arg {a.arg}"
            if any(isinstance(n, ast.For) and isinstance(n.iter, ast.Name) and n.iter.id == a.arg for n in ast.walk(fn)):
                return f"unhashable arg {a.arg}"
    return None


# ---- strict differential testing ----------------------------------------------
def _resolve_fn_callable(ns, fn_name):
    """Resolve `fn_name` in `ns`, falling back to zero-arg-constructible class methods (e.g. `class Solution:`)."""
    if ns is None or not fn_name:
        return None
    f = ns.get(fn_name)
    if callable(f) and not isinstance(f, type):
        return f
    for k, cls_obj in list(ns.items()):
        if isinstance(cls_obj, type) and not k.startswith("__") and hasattr(cls_obj, fn_name):
            meth = getattr(cls_obj, fn_name, None)
            if callable(meth):
                try:
                    cls_obj()
                except Exception:
                    continue
                return lambda *args, _c=cls_obj, _m=fn_name: getattr(_c(), _m)(*args)
    return None


def _run_isolated(f, args):
    """call f(*args) with stdout captured; never raises"""
    buf = io.StringIO()
    old = sys.stdout
    sys.stdout = buf
    try:
        return ("ok", f(*args)), buf.getvalue()
    except _Deadline:
        raise                      # a timed-out probe is neither a result nor an exception of the user's code
    except BaseException as e:  # noqa
        return ("exc", type(e).__name__), buf.getvalue()
    finally:
        sys.stdout = old


def differential_test(orig_code, new_code, fn_name, tags, n_tests=120, int_cap=None, _full=False,
                      budget=4.0, slow=0.01, hints=None, source_tree=None, min_valid=40, stop_at=100, per_call=0.75):
    """Strict randomised differential test of `fn_name`: original vs candidate.

    valid  = BOTH versions returned normally and are strictly equal (return value, arguments after the
             call, stdout, module globals).  ONLY these runs count toward the evidence threshold.
    exc    = both raised the SAME exception type (parity kept; does NOT count as evidence).
    A candidate is kept only with >= min_valid normal runs, else it is "inconclusive" and not applied.
    Stops after stop_at normal runs (or the time budget)."""
    st = {"ok": False, "run": 0, "valid": 0, "exc": 0, "msg": "", "capped": False, "budget_hit": False,
          "skipped": None, "inconclusive": False}
    na = load_namespace(orig_code, "__diff_a__", full=_full)
    nb = load_namespace(new_code, "__diff_b__", full=_full)
    if na is None or nb is None:
        st["msg"] = "failed to load module"
        st["inconclusive"] = True
        return st
    fa, fb = _resolve_fn_callable(na, fn_name), _resolve_fn_callable(nb, fn_name)
    if not callable(fa) or not callable(fb):
        st["msg"] = "function missing"
        st["inconclusive"] = True
        return st
    tags = probe_signature_prioritized(fa, tags)
    try:
        tree_a = source_tree if source_tree is not None else set_parents(ast.parse(orig_code))
        fn_a = next(n for n in ast.walk(tree_a) if isinstance(n, ast.FunctionDef) and n.name == fn_name)
        shapes = shape_map(fn_a, tags, source_tree=tree_a)
    except Exception:
        shapes = {}
    for f in (fa, fb):
        if hasattr(f, "cache_clear"):
            f.cache_clear()
    eff_per_call = min(per_call, max(0.06, budget * 0.12))
    t_start = time.perf_counter()
    best_ok = 0   # largest int input that completed quickly: timeouts shrink the cap toward this
    for i in range(n_tests * 3):
        if st["valid"] >= stop_at or time.perf_counter() - t_start > budget:
            if st["valid"] < stop_at:
                st["budget_hit"] = True
            break
        args = make_small_args(tags, 991 + i * 17, test_idx=i, int_cap=int_cap, hints=hints, shapes=shapes, fn_name=fn_name)
        a1, a2 = copy.deepcopy(args), copy.deepcopy(args)
        g0a, g0b = _globals_snapshot(na), _globals_snapshot(nb)
        t_call = time.perf_counter()
        try:
            (ka, ra), outa = _run_isolated(with_deadline(fa, eff_per_call), a1)
        except _Deadline:
            # the original itself is too slow on this input: drop the cap to the largest size known
            # to complete quickly (geometric shrink, not -1: 2**64 - 1 is still unusable) and skip it
            int_cap = max(1, best_ok) if int_cap is None else min(int_cap, max(1, best_ok, 8))
            st["capped"] = True
            continue
        dt = time.perf_counter() - t_call
        ints = [v for v in args if type(v) is int]
        if dt <= slow and ints:
            best_ok = max(best_ok, max(ints))
        if dt > slow and ints:
            cap = max(1, max(ints) - 1)
            int_cap = cap if int_cap is None else min(int_cap, cap)
            st["capped"] = True
        for f in (fa, fb):
            if hasattr(f, "cache_clear"):
                f.cache_clear()
        fb_cap = max(eff_per_call * 1.5, dt * 3.0)
        try:
            (kb, rb), outb = _run_isolated(with_deadline(fb, fb_cap), a2)
        except _Deadline:
            st["msg"] = f"optimized version exceeded {fb_cap:.2f}s on {_short(args)} where the original finished"
            st["counterexample"] = {"kind": "timeout", "args": _short(args, 180), "expected": _short(ra, 120), "actual": f"<timeout > {fb_cap:.2f}s>"}
            return st
        st["run"] += 1
        if ka == "exc" or kb == "exc":
            if ka != kb:
                which = "original raised %s but optimized returned" % ra if ka == "exc" else "optimized raised %s where original returned" % rb
                st["msg"] = f"{which} on {_short(args)}"
                st["counterexample"] = {
                    "kind": "exception_mismatch",
                    "args": _short(args, 180),
                    "expected": f"raises {ra}" if ka == "exc" else _short(ra, 120),
                    "actual": f"raises {rb}" if kb == "exc" else _short(rb, 120),
                }
                return st
            if ra != rb:
                st["msg"] = f"exception type changed on {_short(args)}: {ra} vs {rb}"
                st["counterexample"] = {"kind": "exception_type", "args": _short(args, 180), "expected": f"raises {ra}", "actual": f"raises {rb}"}
                return st
            if outa != outb:
                st["msg"] = f"stdout differs on a run where both raise ({ra}) on {_short(args)}"
                st["counterexample"] = {"kind": "stdout_mismatch", "args": _short(args, 180), "expected": _short(outa, 120), "actual": _short(outb, 120)}
                return st
            if not strict_equal(a1, a2):
                st["msg"] = f"argument mutation differs on a run where both raise ({ra}) on {_short(args)}"
                st["counterexample"] = {"kind": "mutation_mismatch", "args": _short(args, 180), "expected": _short(a1, 120), "actual": _short(a2, 120)}
                return st
            st["exc"] += 1
            continue
        if not _strict_returns(ra, rb):
            st["msg"] = f"return mismatch on {_short(args)}: {_short(ra)} vs {_short(rb)}"
            st["counterexample"] = {"kind": "return_mismatch", "args": _short(args, 180), "expected": _short(ra, 120), "actual": _short(rb, 120)}
            return st
        if outa != outb:
            st["msg"] = f"stdout differs on {_short(args)}"
            st["counterexample"] = {"kind": "stdout_mismatch", "args": _short(args, 180), "expected": _short(outa, 120), "actual": _short(outb, 120)}
            return st
        if not strict_equal(a1, a2):
            st["msg"] = f"argument mutation differs on {_short(args)}"
            st["counterexample"] = {"kind": "mutation_mismatch", "args": _short(args, 180), "expected": _short(a1, 120), "actual": _short(a2, 120)}
            return st
        if _globals_snapshot(na) != g0a or _globals_snapshot(nb) != g0b:
            st["msg"] = f"module globals changed after the call on {_short(args)}"
            st["counterexample"] = {"kind": "globals_mutated", "args": _short(args, 180), "expected": "unchanged globals", "actual": "globals mutated"}
            return st
        st["valid"] += 1
    eff_min_valid = 15 if (st["budget_hit"] and st["exc"] == 0 and min_valid > 15) else min_valid
    if st["valid"] < eff_min_valid:
        st["msg"] = f"inconclusive: only {st['valid']} normal runs (need {min_valid}); {st['exc']} both-raised runs"
        st["skipped"] = st["msg"]
        st["inconclusive"] = True
        return st
    st["ok"] = True
    st["msg"] = f"{st['valid']} normal runs, {st['exc']} both-raised"
    return st


# ---- honest benchmark protocol -------------------------------------------------
def _mad(xs):
    if not xs:
        return 0.0
    m = _median(xs)
    return _median([abs(x - m) for x in xs])


def _clear_caches(ns):
    """clear lru_cache on the benchmarked function and on every cached callable in its namespace"""
    for v in list(ns.values()):
        if hasattr(v, "cache_clear"):
            try:
                v.cache_clear()
            except Exception:
                pass


def _timed_round(f, ns, argsets, min_sample=0.004, max_reps=4000, copy_args=True):
    """One timed sample.  When `copy_args` is True, every call gets a fresh deepcopy of its arguments
    (made BEFORE the timer starts); when proven non-mutating, `argsets` is reused directly."""
    fresh, reps = [], 0
    t_wall0 = time.perf_counter()
    while reps < max_reps:
        batch = [copy.deepcopy(a) for a in argsets] if copy_args else argsets
        t0 = time.perf_counter()
        _clear_caches(ns)
        for a in batch:
            f(*a)
        dt = time.perf_counter() - t0
        fresh.append(dt)
        reps += len(batch)
        if sum(fresh) >= min_sample or (copy_args and time.perf_counter() - t_wall0 >= 0.05):
            break
    return sum(fresh) / reps


def bench_pair(fa, fb, argsets, rounds=15, warm=3, min_sample=0.004, ns_a=None, ns_b=None, budget=None):
    """15 rounds, random A/B order each round, 3 discarded warm-ups, median of per-round ratios + MAD.
    Caches are cleared and arguments re-copied (when mutated) for every timed call, on both sides."""
    mutates = False
    for idx in range(min(warm, max(1, len(argsets)))):
        ref = argsets[idx % len(argsets)]
        ca = copy.deepcopy(ref)
        cb = copy.deepcopy(ref)
        fa(*ca)
        fb(*cb)
        if not strict_equal(ca, ref) or not strict_equal(cb, ref):
            mutates = True
    _clear_caches(ns_a or {})
    _clear_caches(ns_b or {})
    ta, tb = [], []
    t0_bench = time.perf_counter()
    target_rounds = rounds
    i = 0
    while i < target_rounds:
        i += 1
        order = [("a", fa, ns_a), ("b", fb, ns_b)]
        random.shuffle(order)
        pair_t = 0.0
        for tag, f, ns in order:
            t0_pair = time.perf_counter()
            t = _timed_round(f, ns or {}, argsets, min_sample, copy_args=mutates)
            pair_t += time.perf_counter() - t0_pair
            (ta if tag == "a" else tb).append(t)
        if budget is not None and len(ta) == 1 and pair_t > 0:
            # slow function: fewer, longer rounds still give a stable median (>=3 A/B pairs)
            target_rounds = max(3, min(rounds, int(budget / pair_t)))
        if budget is not None and time.perf_counter() - t0_bench > budget and len(ta) >= 3:
            break
    ratios = [a / b for a, b in zip(ta, tb) if b]
    ratio = _median(ratios) if ratios else None
    spread = (_mad(ratios) / ratio) if ratio else 0.0
    return {"a": _median(ta), "b": _median(tb), "ratio": ratio, "spread": spread,
            "a_spread": (_mad(ta) / _median(ta)) if ta else 0, "b_spread": (_mad(tb) / _median(tb)) if tb else 0,
            "rounds": rounds}


def _scale_stdin_for_bench(stdin, target_n):
    lines = [ln.strip() for ln in (stdin or "").strip().splitlines() if ln.strip()]
    if not lines:
        return stdin, 1
    if len(lines) == 1:
        toks = lines[0].split()
        if len(toks) == 1:
            try:
                v0 = int(toks[0])
                if v0 >= 4:
                    return f"{target_n}\n", target_n
            except ValueError:
                s0 = toks[0]
                if len(s0) >= 2:
                    rep_s = (s0 * ((target_n // len(s0)) + 1))[:target_n]
                    return f"{rep_s}\n", target_n
        elif len(toks) >= 4:
            try:
                xs = [int(t) for t in toks]
                rep = (xs * ((target_n // len(xs)) + 1))[:target_n]
                return " ".join(map(str, rep)) + "\n", target_n
            except ValueError:
                pass
    if len(lines) == 2:
        try:
            hdr = [int(t) for t in lines[0].split()]
            if hdr:
                try:
                    xs = [int(t) for t in lines[1].split()]
                    if hdr[0] == len(xs) and xs:
                        rep = (xs * ((target_n // len(xs)) + 1))[:target_n]
                        new_hdr = " ".join([str(target_n)] + [str(v) for v in hdr[1:]])
                        return f"{new_hdr}\n{' '.join(str(v) for v in rep)}\n", target_n
                except ValueError:
                    pass
                if len(lines[1].split()) == 1 and hdr[0] == len(lines[1]) and len(lines[1]) >= 2:
                    s1 = lines[1]
                    rep_s = (s1 * ((target_n // len(s1)) + 1))[:target_n]
                    new_hdr = " ".join([str(target_n)] + [str(v) for v in hdr[1:]])
                    return f"{new_hdr}\n{rep_s}\n", target_n
        except ValueError:
            pass
    if len(lines) == 3:
        try:
            hdr = [int(t) for t in lines[0].split()]
            if hdr and hdr[0] >= 2:
                try:
                    xs1 = [int(t) for t in lines[1].split()]
                    xs2 = [int(t) for t in lines[2].split()]
                    if hdr[0] == len(xs1) == len(xs2):
                        r1 = (xs1 * ((target_n // len(xs1)) + 1))[:target_n]
                        r2 = (xs2 * ((target_n // len(xs2)) + 1))[:target_n]
                        new_hdr = " ".join([str(target_n)] + [str(v) for v in hdr[1:]])
                        return f"{new_hdr}\n{' '.join(map(str, r1))}\n{' '.join(map(str, r2))}\n", target_n
                except ValueError:
                    pass
                if hdr[0] == len(lines[1]) == len(lines[2]):
                    r1 = (lines[1] * ((target_n // len(lines[1])) + 1))[:target_n]
                    r2 = (lines[2] * ((target_n // len(lines[2])) + 1))[:target_n]
                    new_hdr = " ".join([str(target_n)] + [str(v) for v in hdr[1:]])
                    return f"{new_hdr}\n{r1}\n{r2}\n", target_n
        except ValueError:
            pass
    # Multi-testcase `T` header (`1 + 2*T` lines where each testcase is `nn` + `nn ints` or `nn` + `str`)
    try:
        t_cnt = int(lines[0])
        if 1 <= t_cnt <= 5 and len(lines) == 1 + 2 * t_cnt:
            sub_n = max(16, target_n // t_cnt)
            out_tc = [str(t_cnt)]
            ok_tc = True
            for ti in range(t_cnt):
                sub_res, sub_eff = _scale_stdin_for_bench(f"{lines[1 + 2 * ti]}\n{lines[2 + 2 * ti]}\n", sub_n)
                if sub_eff == 1:
                    ok_tc = False
                    break
                out_tc.extend(sub_res.strip().splitlines())
            if ok_tc:
                return "\n".join(out_tc) + "\n", sub_n * t_cnt
    except ValueError:
        pass
    return stdin, 1


def _wrap_stdin_callable(fn):
    def _runner(stdin_payload):
        old_in, old_out = sys.stdin, sys.stdout
        sys.stdin, sys.stdout = io.StringIO(stdin_payload), io.StringIO()
        try:
            return fn()
        finally:
            sys.stdin, sys.stdout = old_in, old_out
    return _runner


def bench_changed(orig_src, new_src, changed, fn_types, hints, sizes_by_fn, budget=1.5, stdin=""):
    """One honest measurement per CHANGED function, with a per-function time budget.
    `a` / `b` are real per-call seconds; the A/A control times the original against a second,
    freshly compiled copy of itself.  A function that could not be measured records WHY:
    rows[name] = {"error": "no valid inputs" | "time budget" | "measurement failed: ..." }."""
    rows = {}
    if not changed:
        return rows
    na = load_namespace(orig_src, "__bench_a__")
    nb = load_namespace(new_src, "__bench_b__")
    naa = load_namespace(orig_src, "__bench_aa__")
    if na is None or nb is None or naa is None:
        for name in changed:
            rows[name] = {"error": "no valid inputs (module failed to load)"}
        return rows
    gc.disable()
    try:
        for name in changed:
            t_fn = time.perf_counter()
            fa, fb, fa2 = _resolve_fn_callable(na, name), _resolve_fn_callable(nb, name), _resolve_fn_callable(naa, name)
            if not (callable(fa) and callable(fb) and callable(fa2)):
                rows[name] = {"error": "no valid inputs (function missing from a namespace)"}
                continue
            tags = probe_signature_prioritized(fa, fn_types.get(name, []))
            if tags == [] and (stdin or "").strip():
                try:
                    w_fa, w_fb, w_fa2 = _wrap_stdin_callable(fa), _wrap_stdin_callable(fb), _wrap_stdin_callable(fa2)
                    s_in, eff_n = _scale_stdin_for_bench(stdin, 64)
                    try:
                        with_deadline(w_fa, 0.4)(s_in)
                    except (Exception, _Deadline):
                        s_in, eff_n = stdin, 16
                        with_deadline(w_fa, 0.4)(s_in)
                    argsets = [[s_in] for _ in range(4)]
                    left = max(0.3, budget - (time.perf_counter() - t_fn))
                    row = bench_pair(w_fa, w_fb, argsets, rounds=11, ns_a=na, ns_b=nb, budget=left * 0.6)
                    left = max(0.2, budget - (time.perf_counter() - t_fn))
                    aa = bench_pair(w_fa, w_fa2, argsets, rounds=7, ns_a=na, ns_b=naa, budget=left * 0.7)
                    rows[name] = {"n": eff_n, **row, "aa": aa, "aa_dev": abs((aa.get("ratio") or 1.0) - 1.0)}
                except _Deadline:
                    rows[name] = {"error": "time budget"}
                except Exception as e:  # noqa
                    rows[name] = {"error": f"no valid inputs ({type(e).__name__})"}
                continue
            _fn_exp = False
            try:
                _full_t = set_parents(ast.parse(orig_src))
                _full_an = StaticAnalyzer(_full_t)
                _fn = next(x for x in ast.walk(_full_t) if isinstance(x, ast.FunctionDef) and x.name == name)
                _shapes = shape_map(_fn, tags, source_tree=_full_t)     # the same shapes the differential tests use
                _fcx = _full_an.function_cost(name)
                _fn_exp = bool((_fcx and (_fcx.e or _fcx.fact)) or (_full_an.recursion_info(_fn) and not _full_an.is_memoized(_fn)))
            except Exception:
                _shapes = {}
            saved_strat = dict(STRATEGY)
            try:
                if len(fn_types) > 1 and name not in sizes_by_fn:
                    try:
                        choose_adversarial_strategy(fa, tags, exp_like=_fn_exp, shapes=_shapes)
                    except Exception:
                        pass
                default_sizes = [12, 16, 19] if _fn_exp else [64, 256, 1024]
                sizes = sorted({int(x) for x in (sizes_by_fn.get(name) or default_sizes) if 0 < int(x) <= 4096}) or [64]
                size = None
                for cand in sizes:
                    if time.perf_counter() - t_fn > budget * 0.6:
                        break
                    try:
                        probe_args = copy.deepcopy(make_args(tags, cand, 4242, _shapes))
                        t0_c = time.perf_counter()
                        with_deadline(fa, 0.4)(*probe_args)
                        dt_c = time.perf_counter() - t0_c
                        size = cand
                        if cand >= (1024 if dt_c < 0.0001 else 128):
                            break
                    except (Exception, _Deadline):
                        continue
                seed_argsets = None
                if size is None and (_shapes or {}).get("_seeds"):
                    raw_seeds = _shapes["_seeds"]
                    valid_seeds = []
                    for sd in raw_seeds:
                        try:
                            with_deadline(fa, 0.2)(*copy.deepcopy(sd))
                            valid_seeds.append(sd)
                        except (Exception, _Deadline):
                            continue
                    if valid_seeds:
                        size = 16
                        seed_argsets = [copy.deepcopy(valid_seeds[j % len(valid_seeds)]) for j in range(4)]
                if size is None:
                    rows[name] = {"error": "no valid inputs (every generated input raised)"}
                    continue
                if time.perf_counter() - t_fn > budget * 0.75:
                    rows[name] = {"error": "time budget"}
                    continue
                try:
                    argsets = seed_argsets if seed_argsets is not None else [make_args(tags, size, 1000 + size + j, _shapes) for j in range(4)]
                    left = max(0.3, budget - (time.perf_counter() - t_fn))
                    row = bench_pair(fa, fb, argsets, rounds=15, ns_a=na, ns_b=nb, budget=left * 0.6)
                    if time.perf_counter() - t_fn > budget:
                        rows[name] = {"error": "time budget"}
                        continue
                    left = max(0.2, budget - (time.perf_counter() - t_fn))
                    aa = bench_pair(fa, fa2, argsets, rounds=9, ns_a=na, ns_b=naa, budget=left * 0.7)
                    aa_dev = abs((aa.get("ratio") or 1.0) - 1.0)
                    if aa_dev > 0.045:
                        aa2 = bench_pair(fa, fa2, argsets, rounds=15, ns_a=na, ns_b=naa, budget=0.35)
                        if aa2.get("ratio") is not None:
                            aa = aa2
                            aa_dev = abs((aa.get("ratio") or 1.0) - 1.0)
                    rows[name] = {"n": size, **row, "aa": aa, "aa_dev": aa_dev}
                except _Deadline:
                    rows[name] = {"error": "time budget"}
                except Exception as e:  # noqa
                    rows[name] = {"error": f"measurement failed: {type(e).__name__}"}
            finally:
                STRATEGY.update(saved_strat)
    finally:
        gc.enable()
    return rows


def verdict_for(row):
    """Claim a speed-up for THIS function only if
        ratio >= max(1.15, 1 + 3 * spread, 1 + 2 * |A/A - 1|)
    where `spread` is the run-to-run MAD and the A/A term is that function's own control deviation.
    Returns (verdict, spread, claimed, threshold)."""
    ratio = row.get("ratio")
    spread = max(row.get("spread", 0.0), 0.0)
    aa_dev = abs(row.get("aa_dev") or 0.0)
    if not ratio:
        return "no measurable change", spread, False, None
    floor = max(1.15, 1 + 3 * spread, 1 + 2 * aa_dev)
    if ratio >= floor:
        return f"faster at n={row['n']}", spread, True, floor
    if ratio <= 1 / floor:
        return f"slower at n={row['n']}", spread, False, floor
    return f"no measurable change (needs {floor:.2f}x)", spread, False, floor


