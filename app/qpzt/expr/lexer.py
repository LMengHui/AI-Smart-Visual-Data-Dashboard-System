class Token:
    __slots__ = ("kind", "value", "position")

    def __init__(self, kind, value, position):
        self.kind = kind
        self.value = value
        self.position = position

    def __repr__(self):
        return "Token(%s,%r)" % (self.kind, self.value)


class LexError(Exception):
    pass


OPERATORS = {"+", "-", "*", "/"}
BRACKETS = {"(": ")", ")": "("}


def _is_ident_start(char):
    return char.isalpha() or char == "_" or "\u4e00" <= char <= "\u9fa5"


def tokenize(source):
    text = source or ""
    tokens = []
    index = 0
    length = len(text)
    while index < length:
        char = text[index]
        if char in " \t\r\n":
            index += 1
            continue
        if char in OPERATORS or char in BRACKETS:
            tokens.append(Token("op", char, index))
            index += 1
            continue
        if char.isdigit() or (char == "." and index + 1 < length and text[index + 1].isdigit()):
            start = index
            seen_dot = False
            while index < length:
                current = text[index]
                if current.isdigit():
                    index += 1
                    continue
                if current == "." and not seen_dot:
                    seen_dot = True
                    index += 1
                    continue
                break
            raw = text[start:index]
            if index < length and text[index] == "%":
                index += 1
                tokens.append(Token("number", float(raw) / 100.0, start))
            else:
                tokens.append(Token("number", float(raw), start))
            continue
        if _is_ident_start(char):
            start = index
            index += 1
            while index < length and (text[index].isalnum() or text[index] == "_" or "\u4e00" <= text[index] <= "\u9fa5"):
                index += 1
            tokens.append(Token("ident", text[start:index], start))
            continue
        raise LexError("公式第 %d 个字符 %s 无法识别" % (index + 1, char))
    tokens.append(Token("eof", "", length))
    return tokens


def identifiers(tokens):
    return [token.value for token in tokens if token.kind == "ident"]


def describe(tokens):
    return " ".join("%s:%s" % (token.kind, token.value) for token in tokens if token.kind != "eof")
