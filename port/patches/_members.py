"""Members of a recovered C# file, for table-driven global patches (#840, #841) and their evidence script
(_analysis/work/sweep/sweep_math.py). Our own code; it reads Rewind's layout (tabs, braces on their own lines).

members(text) -> list of Member: the type chain (enclosing type names, outermost first), the member's IL-style name
(Name, get_X / set_X, .ctor, .cctor, op_X, Finalize, Item accessors), the overload's parameter count, and the
character span of its body (or of its expression for `=>` members). Lambdas, local functions, and iterator / async
bodies belong to the member that holds them, as the compiler's generated methods are named after it.
"""
import re

# the sites of #840 and #841, counted the same way by the patches and by the evidence script
SITE_ZERO = re.compile(r'(?<![\w.])0(?P<lit>f|\.0f|\.0|\.0d|d)? - ')
MATH_FNS = ['Sin', 'Cos', 'Tan', 'Sqrt', 'Pow', 'Exp', 'Log', 'Log10', 'Acos', 'Asin', 'Atan', 'Atan2', 'Floor', 'Ceiling',
            'Round', 'Abs', 'Sinh', 'Cosh', 'Tanh', 'Truncate']
MATH_CALL = re.compile(r'(?P<cast>\(float\))?(?<![\w.])(?P<q>System\.)?Math\.(?P<fn>' + '|'.join(MATH_FNS) + r')\(')

TYPE = re.compile(r'\b(class|struct|interface|record)\s+(\w+)')
OPS = {'+': ('op_UnaryPlus', 'op_Addition'), '-': ('op_UnaryNegation', 'op_Subtraction'), '*': (None, 'op_Multiply'),
       '/': (None, 'op_Division'), '%': (None, 'op_Modulus'), '==': (None, 'op_Equality'), '!=': (None, 'op_Inequality'),
       '<': (None, 'op_LessThan'), '>': (None, 'op_GreaterThan'), '<=': (None, 'op_LessThanOrEqual'),
       '>=': (None, 'op_GreaterThanOrEqual'), '!': ('op_LogicalNot', None), '~': ('op_OnesComplement', None),
       '++': ('op_Increment', None), '--': ('op_Decrement', None), 'true': ('op_True', None), 'false': ('op_False', None),
       '&': (None, 'op_BitwiseAnd'), '|': (None, 'op_BitwiseOr'), '^': (None, 'op_ExclusiveOr'),
       '<<': (None, 'op_LeftShift'), '>>': (None, 'op_RightShift')}


class Member:
    __slots__ = ('chain', 'name', 'params', 'start', 'end', 'line')

    def __init__(self, chain, name, params, start, end, line):
        self.chain, self.name, self.params, self.start, self.end, self.line = chain, name, params, start, end, line

    def key(self):
        return '+'.join(self.chain) + '::' + self.name


def _params(header):
    i = header.find('(')
    if i < 0:
        return 0
    depth, j, n, seen = 0, i, 0, False
    while j < len(header):
        c = header[j]
        if c in '(<[':
            depth += 1
        elif c in ')>]':
            depth -= 1
            if depth == 0:
                break
        elif c == ',' and depth == 1:
            n += 1
        elif depth >= 1 and not c.isspace():
            seen = True
        j += 1
    return n + 1 if seen else 0


def _method_name(header, type_name):
    h = re.sub(r'\[[^\]]*\]\s*', '', header).strip()
    m = re.search(r'\b(implicit|explicit)\s+operator\b', h)
    if m:
        return 'op_Implicit' if m.group(1) == 'implicit' else 'op_Explicit'
    m = re.search(r'\boperator\s*(\+\+|--|==|!=|<=|>=|<<|>>|true|false|[-+*/%<>!~&|^])\s*\(', h)
    if m:
        un, bi = OPS[m.group(1)]
        return (un if _params(h) == 1 else bi) or bi or un
    m = re.match(r'~\s*(\w+)\s*\(', h)
    if m:
        return 'Finalize'
    head = h[:h.find('(')]
    head = re.sub(r'<[^<>]*(<[^<>]*>[^<>]*)*>\s*$', '', head).rstrip()
    m = re.search(r'(\w+)\s*$', head)
    if not m:
        return None
    name = m.group(1)
    if name == type_name:
        return '.cctor' if re.search(r'\bstatic\b', head) else '.ctor'
    return name


def _prop_name(header):
    h = re.sub(r'\[[^\]]*\]\s*', '', header).strip() if 'this[' not in header else header
    if re.search(r'\bthis\s*\[', h):
        return 'Item'
    m = re.search(r'(\w+)\s*$', h)
    return m.group(1) if m else None


def members(text):
    """the members of one file (see the module's text); unparsed regions are simply not members"""
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(nl)
    pos, offs = 0, []
    for ln in lines:
        offs.append(pos)
        pos += len(ln) + len(nl)
    out = []
    stack = []   # (kind, name, indent, line index, header)
    prev = None  # (index, stripped) of the last significant line
    for i, ln in enumerate(lines):
        s = ln.strip()
        ind = len(ln) - len(ln.lstrip('\t'))
        if s == '{':
            kind, name, header = 'block', None, ''
            parent = stack[-1] if stack else None
            if prev is not None:
                ph = prev[1]
                tm = TYPE.search(ph)
                if tm and '(' in ph and ph.find('(') < tm.start():
                    tm = None
                if tm and not ph.endswith(';'):
                    kind, name = 'type', tm.group(2)
                elif parent and parent[0] == 'prop' and ph in ('get', 'set', 'add', 'remove', 'init'):
                    kind, name = 'member', {'get': 'get_', 'set': 'set_', 'init': 'set_', 'add': 'add_', 'remove': 'remove_'}[ph] + parent[1]
                    header = parent[4]
                elif parent and parent[0] == 'type':
                    if '(' in ph and not ph.startswith(('if', 'while', 'for', 'switch', 'catch', 'using', 'lock', 'fixed')):
                        nm = _method_name(ph, parent[1])
                        if nm:
                            kind, name, header = 'member', nm, ph
                    elif not ph.endswith((';', ',')) and not ph.startswith('//'):
                        nm = _prop_name(ph)
                        if nm:
                            kind, name, header = 'prop', nm, ph
            stack.append((kind, name, ind, i, header))
            prev = None
            continue
        if s == '}' or s.startswith('}'):
            if stack and stack[-1][2] == ind:
                kind, name, _, start, header = stack.pop()
                if kind == 'member':
                    chain = tuple(f[1] for f in stack if f[0] == 'type')
                    if chain and (not stack or stack[-1][0] in ('type', 'prop')):
                        out.append(Member(chain, name, _params(header), offs[start], offs[i] + len(ln), start + 1))
            prev = None
            continue
        if not s or s.startswith('[') and s.endswith(']') or s.startswith('//'):
            continue
        parent = stack[-1] if stack else None
        if parent and parent[0] == 'type' and '=>' in s and s.endswith(';'):
            head = s[:s.index('=>')]
            if '(' in head:
                nm = _method_name(head, parent[1])
            else:
                nm = _prop_name(head)
                nm = ('get_' + nm) if nm else None
            if nm:
                chain = tuple(f[1] for f in stack if f[0] == 'type')
                out.append(Member(chain, nm, _params(head) if '(' in head else 0, offs[i] + ln.index('=>'), offs[i] + len(ln), i + 1))
        elif parent and parent[0] == 'prop' and re.match(r'^(get|set|init)\s*=>', s):
            nm = ('get_' if s.startswith('get') else 'set_') + parent[1]
            chain = tuple(f[1] for f in stack if f[0] == 'type')
            out.append(Member(chain, nm, 0, offs[i] + ln.index('=>'), offs[i] + len(ln), i + 1))
        prev = (i, s)
    return out


def strip_comments(text):
    """the text with // comments and string / char literals blanked (same length), so site searches skip them"""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = ' '
            i = j
        elif c == '"' or c == "'":
            q = c
            verbatim = c == '"' and i > 0 and text[i - 1] == '@'
            j = i + 1
            while j < n:
                if not verbatim and text[j] == '\\':
                    j += 2
                    continue
                if text[j] == q:
                    if verbatim and j + 1 < n and text[j + 1] == q:
                        j += 2
                        continue
                    break
                if text[j] == '\n':
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                out[k] = ' '
            i = j + 1
        else:
            i += 1
    return ''.join(out)
