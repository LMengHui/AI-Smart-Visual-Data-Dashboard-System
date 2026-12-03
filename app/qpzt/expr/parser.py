from . import lexer

PRECEDENCE = {"+": 1, "-": 1, "*": 2, "/": 2}


class ParseError(Exception):
    pass


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.index = 0

    def peek(self):
        return self.tokens[self.index]

    def take(self):
        token = self.tokens[self.index]
        self.index += 1
        return token

    def expect(self, value):
        token = self.peek()
        if token.kind == "eof":
            raise ParseError("公式不完整，缺少 %s" % value)
        if token.value != value:
            raise ParseError("第 %d 个字符附近应为 %s，实际为 %s" % (token.position + 1, value, token.value))
        return self.take()

    def parse(self):
        node = self.expression()
        tail = self.peek()
        if tail.kind != "eof":
            raise ParseError("第 %d 个字符起存在多余内容" % (tail.position + 1))
        return node

    def expression(self):
        node = self.term()
        while self.peek().kind == "op" and self.peek().value in ("+", "-"):
            operator = self.take().value
            right = self.term()
            node = ("binary", operator, node, right)
        return node

    def term(self):
        node = self.unary()
        while self.peek().kind == "op" and self.peek().value in ("*", "/"):
            operator = self.take().value
            right = self.unary()
            node = ("binary", operator, node, right)
        return node

    def unary(self):
        token = self.peek()
        if token.kind == "op" and token.value in ("+", "-"):
            self.take()
            child = self.unary()
            if token.value == "-":
                return ("unary", "-", child)
            return child
        return self.primary()

    def primary(self):
        token = self.peek()
        if token.kind == "number":
            self.take()
            return ("num", token.value)
        if token.kind == "ident":
            self.take()
            return ("ref", token.value)
        if token.kind == "op" and token.value == "(":
            self.take()
            node = self.expression()
            self.expect(")")
            return node
        if token.kind == "eof":
            raise ParseError("公式意外结束")
        raise ParseError("第 %d 个字符出现无法解析的 %s" % (token.position + 1, token.value))


def parse(source):
    text = (source or "").strip()
    if not text:
        raise ParseError("公式不能为空")
    tokens = lexer.tokenize(text)
    return Parser(tokens).parse()


def references(node):
    if node[0] == "ref":
        return [node[1]]
    if node[0] == "num":
        return []
    if node[0] == "unary":
        return references(node[2])
    left = references(node[2])
    right = references(node[3])
    merged = list(left)
    for name in right:
        if name not in merged:
            merged.append(name)
    return merged


def depth(node):
    if node[0] in ("num", "ref"):
        return 1
    if node[0] == "unary":
        return 1 + depth(node[2])
    return 1 + max(depth(node[2]), depth(node[3]))


def render(node):
    if node[0] == "num":
        value = node[1]
        if float(value).is_integer():
            return str(int(value))
        return ("%.6f" % value).rstrip("0").rstrip(".")
    if node[0] == "ref":
        return node[1]
    if node[0] == "unary":
        return "-%s" % render(node[2])
    operator = node[1]
    left = render(node[2])
    right = render(node[3])
    if node[2][0] == "binary" and PRECEDENCE.get(node[2][1], 0) < PRECEDENCE.get(operator, 0):
        left = "(%s)" % left
    if node[3][0] == "binary" and PRECEDENCE.get(node[3][1], 0) <= PRECEDENCE.get(operator, 0):
        right = "(%s)" % right
    return "%s %s %s" % (left, operator, right)


def collect_numbers(node):
    if node[0] == "num":
        return [node[1]]
    if node[0] == "ref":
        return []
    if node[0] == "unary":
        return collect_numbers(node[2])
    return collect_numbers(node[2]) + collect_numbers(node[3])


def substitute(node, mapping):
    if node[0] == "ref":
        name = node[1]
        if name in mapping:
            return mapping[name]
        return node
    if node[0] == "num":
        return node
    if node[0] == "unary":
        return ("unary", node[1], substitute(node[2], mapping))
    return ("binary", node[1], substitute(node[2], mapping), substitute(node[3], mapping))
