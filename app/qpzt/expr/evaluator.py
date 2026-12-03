from .. import numfmt
from . import lexer, parser


class EvalError(Exception):
    pass


def evaluate(node, resolver, decimals=None):
    kind = node[0]
    if kind == "num":
        return node[1]
    if kind == "ref":
        value = resolver(node[1])
        if value is None:
            raise EvalError("字段 %s 没有可用数值" % node[1])
        return numfmt.to_float(value)
    if kind == "unary":
        return -evaluate(node[2], resolver, None)
    operator = node[1]
    left = evaluate(node[2], resolver, None)
    right = evaluate(node[3], resolver, None)
    if operator == "+":
        value = left + right
    elif operator == "-":
        value = left - right
    elif operator == "*":
        value = left * right
    else:
        if abs(right) < numfmt.EPSILON:
            raise EvalError("公式出现除数为零")
        value = left / right
    return numfmt.round_half_up(value, decimals) if decimals is not None else value


def safe_evaluate(node, resolver, decimals=4):
    try:
        return evaluate(node, resolver, decimals)
    except EvalError:
        return None


def formula_value(source, resolver, decimals=4):
    tree = parser.parse(source)
    return safe_evaluate(tree, resolver, decimals)


def batch(source, rows, decimals=4):
    tree = parser.parse(source)
    names = parser.references(tree)
    result = []
    for row in rows:
        def resolver(name, current=row):
            if name in current:
                return current[name]
            raise EvalError("结果集中没有字段 %s" % name)

        result.append(safe_evaluate(tree, resolver, decimals))
    return names, result


def validate(source, available):
    tree = parser.parse(source)
    names = parser.references(tree)
    unknown = [name for name in names if name not in available]
    if unknown:
        raise EvalError("公式引用了不存在的字段：%s" % "、".join(unknown))
    if not names:
        raise EvalError("公式至少要引用一个指标或字段")
    return {"references": names, "depth": parser.depth(tree), "normalized": parser.render(tree)}


def tokenize(source):
    return [token for token in lexer.tokenize(source) if token.kind != "eof"]
