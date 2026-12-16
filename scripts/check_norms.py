#!/usr/bin/env python3
"""Auditor estático del código C de Rat in a Maze.

Revisa las reglas de referencias/norm-prog-c.pdf y las prohibiciones
explícitas del proyecto (PLAN.md, §3.2) en archivos .c y .h.

Uso:
   python3 scripts/check_norms.py [--strict] <archivo o directorio> ...
   python3 scripts/check_norms.py --self-test
   python3 scripts/check_norms.py --rules

Cada hallazgo se informa como "ruta:línea: nivel [regla] mensaje":
   error  incumple la norma o una prohibición explícita del plan;
   aviso  se aparta del estilo de los ejemplos de la cátedra.
De un directorio se revisan los *.c y *.h que contiene (sin subcarpetas).

Código de salida: 0 sin errores (con --strict, tampoco avisos); 1 si hay
hallazgos; 2 si el uso es incorrecto o no hay archivos que revisar.

No es un compilador: trabaja sobre tokens, después de quitar los comentarios
y el contenido de los literales de cadena y de carácter. Lo que no reconoce
lo informa como [sintaxis], para revisarlo a mano.
"""

import bisect
import os
import re
import sys
import tempfile


RULES = {
    # Norma §1.1: palabras reservadas, malloc, casting y prototipos.
    'palabra-reservada': ('error', 'Palabra reservada fuera de §1.1 (typedef, switch, case, do, '
                                   'double, short, const, static, enum, goto, continue...).'),
    'funcion-prohibida': ('error', 'malloc (§1.1); realloc, qsort, atoi, atol y atof (plan §3.2).'),
    'cast': ('error', 'Conversión forzada de tipo (casting), que se debe evitar (§1.1).'),
    'prototipo': ('error', 'Prototipo de función o declaración adelantada (§1.1).'),
    # Norma §1.2: operadores.
    'incremento': ('error', 'Operadores ++ y -- (§1.2).'),
    'asignacion-compuesta': ('error', 'Operadores +=, -=, *=, /=, %=, &=, |=, ^=, <<= y >>= (fuera de §1.2).'),
    'ternario': ('error', 'Operador ?: (fuera de §1.2).'),
    'bitwise': ('error', 'Operadores bit a bit &, |, ^, << y >> (fuera de §1.2); el & de dirección '
                         'sí se permite.'),
    'operador': ('error', 'Símbolo ":" fuera de un ?: (etiqueta, case o campo de bits).'),
    # Norma §2: estructura del programa y legibilidad.
    'orden': ('error', 'Función invocada antes de estar definida (§2).'),
    'declaracion-medio': ('error', 'Variable local declarada después de una instrucción (§2).'),
    'declaracion-bloque': ('error', 'Variable local declarada en un bloque interno (§2).'),
    'declaracion-for': ('error', 'Declaración dentro de for (...) (§2).'),
    'espacios': ('error', 'Falta un espacio entre los operandos y un operador binario (§2).'),
    'sangria': ('error', 'Sangría que no es múltiplo de 3 espacios, o directiva fuera de la columna 1.'),
    'tabulador': ('error', 'Tabulador (plan §3.2: sangría de 3 espacios).'),
    'global': ('error', 'Variable global (§2 pide evitarlas; el plan las prohíbe).'),
    'vla': ('error', 'Arreglo de largo variable en la pila (§4 lo desaconseja; plan §3.2).'),
    # Plan §3.2 (tomado de la norma y de los ejemplos).
    'inicializacion': ('error', 'Inicialización en la declaración (plan §3.2: asignar en el cuerpo).'),
    'typedef-biblioteca': ('error', 'Typedef de biblioteca como size_t, clock_t o uint8_t (plan §3.2).'),
    'cabecera-prohibida': ('error', '#include de stdbool.h, stdint.h o inttypes.h (plan §3.2).'),
    'preprocesador': ('error', 'Directiva distinta de #include y #define, como las guardas #ifndef '
                               '(plan §3.2 y §5.1).'),
    'include-ruta': ('error', '#include "..." con carpeta (PLAN.md §4, invariante 1).'),
    'macro-funcion': ('error', '#define con parámetros (solo constantes, plan §3.2).'),
    'encabezado': ('error', 'Bloque de encabezado ausente o incompleto (archivo, Programmer, '
                            'Santiago de Chile y fecha).'),
    'bloque-funcion': ('error', 'Falta el bloque /*, *, */ justo antes de la función.'),
    'main': ('error', 'main debe ser int main, estar en un .c y ser la última función.'),
    'orden-archivo': ('error', 'Orden distinto de #include, #define, struct, funciones y main.'),
    'nombre-funcion': ('error', 'Función que no está en PascalCase.'),
    'nombre-variable': ('error', 'Variable, parámetro o campo que no está en minúsculas.'),
    'nombre-define': ('error', '#define que no está en MAYÚSCULAS.'),
    'sintaxis': ('error', 'Construcción que el auditor no reconoce: revisar a mano.'),
    # Estilo de los ejemplos de la cátedra.
    'lineas-blanco': ('aviso', 'No hay exactamente 2 líneas en blanco antes del bloque de una función.'),
    'linea-blanco': ('aviso', 'Falta la línea en blanco tras la llave que abre una función o un struct, '
                              'o entre las declaraciones y la primera instrucción.'),
    'coma': ('aviso', 'Espacio tras la coma entre los argumentos de una llamada '
                      '(los ejemplos escriben calloc(n,sizeof(int))).'),
    'llave': ('aviso', 'Llave { sola en su línea, o else en la misma línea que }.'),
    'nombre-struct': ('aviso', 'Struct que no está en PascalCase.'),
    'ascii': ('aviso', 'Carácter no ASCII.'),
    'crlf': ('aviso', 'Fin de línea CRLF (Windows).'),
    'caracter': ('aviso', 'Carácter inesperado fuera de literales y comentarios.'),
}

C_KEYWORDS = frozenset("""
    auto break case char const continue default do double else enum extern
    float for goto if inline int long register restrict return short signed
    sizeof static struct switch typedef union unsigned void volatile while
    _Alignas _Alignof _Atomic _Bool _Complex _Generic _Imaginary _Noreturn
    _Static_assert _Thread_local alignas alignof bool constexpr false nullptr
    static_assert thread_local true typeof typeof_unqual asm __asm__
    __attribute__ __extension__ __inline __inline__ __restrict __restrict__
    __typeof__
""".split())

# Palabras reservadas de C que permite §1.1 (más else y sizeof, que usan el
# manual y los cuatro ejemplos).
ALLOWED_KEYWORDS = frozenset("""
    void int char float unsigned long if else while for break return struct sizeof
""".split())

# Palabras con las que puede empezar o componerse el tipo de una declaración.
DECL_WORDS = frozenset("""
    void char int float unsigned long double short signed const volatile static
    extern register auto struct union enum FILE bool _Bool inline restrict
    typedef _Atomic _Complex _Thread_local thread_local constexpr
""".split())

TAG_WORDS = frozenset(('struct', 'union', 'enum'))
CONTROL_WORDS = frozenset(('if', 'while', 'for', 'switch'))

FORBIDDEN_FUNCS = {
    'malloc': 'malloc es la única función de biblioteca prohibida (§1.1): usar calloc.',
    'realloc': 'realloc se evita por coherencia con la prohibición de malloc (plan §3.2).',
    'qsort': 'qsort exige un comparador con const void * (plan §3.2): usar el merge sort propio.',
    'atoi': 'atoi no detecta errores: usar strtoul y validar signo, rango y texto sobrante (plan §3.2).',
    'atol': 'atol no detecta errores: usar strtoul y validar signo, rango y texto sobrante (plan §3.2).',
    'atoll': 'atoll no detecta errores: usar strtoul y validar signo, rango y texto sobrante (plan §3.2).',
    'atof': 'atof no detecta errores: usar strtod y validar el texto sobrante (plan §3.2).',
}
FORBIDDEN_HEADERS = frozenset(('stdbool.h', 'stdint.h', 'inttypes.h'))

COMPOUND_ASSIGN = frozenset(('+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>='))
BITWISE_OPS = frozenset(('|', '^', '<<', '>>'))
ALWAYS_BINARY = frozenset(('=', '==', '!=', '<', '>', '<=', '>=', '/', '%', '&&', '||'))
MAYBE_BINARY = frozenset(('+', '-', '*'))
OPERAND_START_OPS = frozenset(('(', '-', '+', '!', '~', '*', '&', '++', '--', '{'))

# Typedefs de C y POSIX con nombre conocido. No basta el sufijo _t: un
# identificador propio como wall_t no es un tipo de biblioteca.
LIB_TYPEDEF_RE = re.compile(
    r'^(?:s?size|ptrdiff|wchar|wint|fpos|sig_atomic|max_align|time|clock|clockid|suseconds|useconds'
    r'|off|pid|uid|gid|id|mode|rlim|dev|ino|nlink|blksize|blkcnt|socklen'
    r'|u?intptr|u?intmax|u?int(?:_fast|_least)?(?:8|16|32|64))_t$')
PASCAL_RE = re.compile(r'^[A-Z][A-Za-z0-9]*$')
LOWER_RE = re.compile(r'^[a-z][a-z0-9_]*$')
UPPER_RE = re.compile(r'^[A-Z][A-Z0-9_]*$')

HEADER_OPEN_RE = re.compile(r'^/\*{10,}\s*$')
HEADER_CLOSE_RE = re.compile(r'^ \*{10,}/\s*$')
HEADER_LINE_RE = re.compile(r'^ \*(\s.*)?$')
HEADER_PROGRAMMER_RE = re.compile(r'^ \* Programmers?: \S')
HEADER_DATE_RE = re.compile(r'^ \* Santiago de Chile, \d{1,2}/\d{1,2}/\d{4}\s*$')
BLOCK_OPEN_RE = re.compile(r'^/\*\s*$')
BLOCK_LINE_RE = re.compile(r'^ \*(\s.*)?$')
BLOCK_CLOSE_RE = re.compile(r'^ \*/\s*$')

TOKEN_RE = re.compile(
    r'(?P<ws>\s+)'
    r'|(?P<num>0[xX][0-9a-fA-F]+[uUlL]*|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?[uUlLfF]*)'
    r'|(?P<id>[A-Za-z_]\w*)'
    r'|(?P<str>"[^"\n]*")'
    r"|(?P<chr>'[^'\n]*')"
    r'|(?P<op>\.\.\.|<<=|>>=|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||\+=|-=|\*=|/=|%=|&=|\^=|\|=|##'
    r'|[-+*/%=<>!&|^~?:;,.()\[\]{}#])'
    r'|(?P<other>.)'
)


def is_type_word(word):
    return word in DECL_WORDS or bool(LIB_TYPEDEF_RE.match(word))


class Tok:
    __slots__ = ('kind', 'val', 'line', 'start', 'end')

    def __init__(self, kind, val, line, start, end):
        self.kind = kind
        self.val = val
        self.line = line
        self.start = start
        self.end = end

    def is_op(self, *vals):
        return self.kind == 'op' and self.val in vals


def strip_code(text):
    """Copia del mismo largo: comentarios en blanco (se conservan los saltos de
    línea) y el contenido de cada literal reemplazado por '_' (se conservan las
    comillas). Así las posiciones y los números de línea no cambian."""
    out = []
    i = 0
    n = len(text)
    state = 'code'
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ''
        if state == 'code':
            if ch == '/' and nxt == '*':
                out.append('  ')
                i += 2
                state = 'block'
            elif ch == '/' and nxt == '/':
                out.append('  ')
                i += 2
                state = 'line'
            elif ch == '"' or ch == "'":
                out.append(ch)
                i += 1
                state = ch
            else:
                out.append(ch)
                i += 1
        elif state == 'block':
            if ch == '*' and nxt == '/':
                out.append('  ')
                i += 2
                state = 'code'
            else:
                out.append('\n' if ch == '\n' else ' ')
                i += 1
        elif state == 'line':
            if ch == '\n':
                out.append('\n')
                state = 'code'
            else:
                out.append(' ')
            i += 1
        else:
            if ch == '\\' and nxt:
                out.append('_\n' if nxt == '\n' else '__')
                i += 2
            elif ch == state:
                out.append(ch)
                i += 1
                state = 'code'
            elif ch == '\n':
                out.append('\n')
                i += 1
                state = 'code'
            else:
                out.append('_')
                i += 1
    return ''.join(out)


def tokenize(clean):
    starts = [0] + [m.end() for m in re.finditer('\n', clean)]
    toks = []
    for m in TOKEN_RE.finditer(clean):
        kind = m.lastgroup
        if kind == 'ws':
            continue
        line = bisect.bisect_right(starts, m.start())
        toks.append(Tok(kind, m.group(), line, m.start(), m.end()))
    return toks


def match_brackets(toks):
    pairs = {'(': ')', '[': ']', '{': '}'}
    match = {}
    stack = []
    for i, t in enumerate(toks):
        if t.kind != 'op':
            continue
        if t.val in pairs:
            stack.append(i)
        elif t.val in (')', ']', '}'):
            while stack:
                o = stack.pop()
                if pairs[toks[o].val] == t.val:
                    match[o] = i
                    match[i] = o
                    break
    return match


def split_commas(toks, a, b, match):
    parts = []
    s = a
    k = a
    while k < b:
        t = toks[k]
        if t.kind == 'op' and t.val in ('(', '[', '{') and k in match and match[k] > k:
            k = match[k] + 1
            continue
        if t.is_op(','):
            parts.append((s, k))
            s = k + 1
        k += 1
    parts.append((s, b))
    return [(x, y) for (x, y) in parts if y > x]


class SourceFile:
    """Un archivo .c o .h ya analizado."""

    def __init__(self, path, text, name=None):
        self.path = path
        self.name = name if name is not None else os.path.basename(path)
        self.findings = []
        self.defs = []            # (índice del token del nombre, nombre)
        self.calls = []           # (índice del token, nombre, línea)
        self.local_includes = []  # (línea, archivo)
        self.items = []           # (línea, rango, descripción): orden del archivo
        self._analyze(text)

    def add(self, line, rule, msg):
        self.findings.append((line, rule, msg))

    # ------------------------------------------------------------------ pasos
    def _analyze(self, text):
        crlf = text.count('\r\n')
        if crlf:
            self.add(1, 'crlf', f'{crlf} líneas terminan en CRLF: convertir a LF.')
            text = text.replace('\r\n', '\n')
        self.raw = text.split('\n')
        self.clean = strip_code(text)
        self.clean_lines = self.clean.split('\n')
        pp_lines = set()
        for k, s in enumerate(self.clean_lines, 1):
            if s.lstrip().startswith('#'):
                pp_lines.add(k)
        self.pp_toks = {}
        main = []
        for t in tokenize(self.clean):
            if t.line in pp_lines:
                self.pp_toks.setdefault(t.line, []).append(t)
            else:
                main.append(t)
        self.T = main
        self.match = match_brackets(main)
        self._check_raw_lines(pp_lines)
        self._check_header()
        self._check_preprocessor(sorted(pp_lines))
        self._check_tokens(main, self.match, in_code=True)
        self._parse_structure()
        self._check_item_order()

    def _check_raw_lines(self, pp_lines):
        for k, raw in enumerate(self.raw, 1):
            if '\t' in raw:
                self.add(k, 'tabulador', 'Tabulador: sangrar con 3 espacios.')
            if any(ord(ch) > 127 for ch in raw):
                self.add(k, 'ascii', 'Carácter no ASCII (acento, comilla tipográfica...).')
            clean = self.clean_lines[k - 1] if k - 1 < len(self.clean_lines) else ''
            if not clean.strip():
                continue
            lead_ws = raw[:len(raw) - len(raw.lstrip(' \t'))]
            if '\t' in lead_ws:
                continue
            if k in pp_lines:
                if lead_ws:
                    self.add(k, 'sangria', 'La directiva debe empezar en la columna 1.')
            elif len(lead_ws) % 3:
                self.add(k, 'sangria', f'Sangría de {len(lead_ws)} espacios: debe ser múltiplo de 3.')

    def _check_header(self):
        lines = self.raw
        if not lines or not HEADER_OPEN_RE.match(lines[0]):
            self.add(1, 'encabezado', 'El archivo debe empezar con el bloque /*****... de encabezado '
                                      '(archivo, descripción, Programmer, Santiago de Chile y fecha).')
            return
        end = None
        for k in range(1, min(len(lines), 80)):
            if HEADER_CLOSE_RE.match(lines[k]):
                end = k
                break
            if not HEADER_LINE_RE.match(lines[k]):
                self.add(k + 1, 'encabezado', 'Línea del encabezado sin el prefijo " *".')
                return
        if end is None:
            self.add(1, 'encabezado', 'Bloque de encabezado sin cerrar con " *****.../".')
            return
        body = lines[1:end]
        file_re = re.compile(r'^ \* ' + re.escape(self.name) + r' ?:')
        if not any(file_re.match(s) for s in body):
            self.add(2, 'encabezado', f'Falta la línea " * {self.name} : descripción" en el encabezado.')
        if not any(HEADER_PROGRAMMER_RE.match(s) for s in body):
            self.add(2, 'encabezado', 'Falta la línea " * Programmer: ..." en el encabezado.')
        if not any(HEADER_DATE_RE.match(s) for s in body):
            self.add(2, 'encabezado', 'Falta la línea " * Santiago de Chile, d/m/aaaa" en el encabezado.')

    def _check_preprocessor(self, lines):
        for k in lines:
            clean = self.clean_lines[k - 1]
            raw = self.raw[k - 1]
            m = re.match(r'\s*#\s*([A-Za-z_]\w*)?', clean)
            directive = m.group(1) or ''
            if directive == 'include':
                self.items.append((k, 1, '#include'))
                mi = re.match(r'\s*#\s*include\s*(?:<([^>]*)>|"([^"]*)")', raw)
                if mi is None:
                    self.add(k, 'sintaxis', '#include mal formado.')
                elif mi.group(1) is not None:
                    hdr = mi.group(1).strip()
                    if hdr in FORBIDDEN_HEADERS:
                        self.add(k, 'cabecera-prohibida',
                                 f'<{hdr}> no se usa: booleanos con unsigned char y #define, '
                                 'enteros con tipos base (plan §3.2).')
                else:
                    hdr = mi.group(2)
                    if '/' in hdr or '\\' in hdr:
                        self.add(k, 'include-ruta',
                                 f'"{hdr}": las inclusiones locales van sin carpeta (PLAN.md §4, invariante 1).')
                    self.local_includes.append((k, hdr))
            elif directive == 'define':
                self.items.append((k, 2, '#define'))
                toks = self.pp_toks.get(k, [])
                if len(toks) < 3 or toks[2].kind != 'id':
                    self.add(k, 'sintaxis', '#define mal formado.')
                    continue
                name = toks[2]
                if not UPPER_RE.match(name.val):
                    self.add(k, 'nombre-define', f'#define {name.val}: las constantes van en MAYÚSCULAS.')
                body = toks[3:]
                if body and body[0].is_op('(') and body[0].start == name.end:
                    self.add(k, 'macro-funcion',
                             f'#define {name.val}(...): solo se definen constantes, sin parámetros.')
                    bm = match_brackets(body)
                    body = body[bm.get(0, len(body) - 1) + 1:]
                self._check_tokens(body, match_brackets(body), in_code=False)
            else:
                shown = '#' + directive if directive else '#'
                self.add(k, 'preprocesador',
                         f'{shown}: solo se usan #include y #define, sin guardas #ifndef/#endif '
                         '(cadena de inclusión lineal, plan §5.1).')

    # ------------------------------------------------------ análisis de tokens
    def _space_at(self, pos):
        if pos < 0 or pos >= len(self.clean):
            return True
        return self.clean[pos] in ' \t\n'

    def _is_type_list(self, toks, a, b):
        saw_type = False
        k = a
        while k < b:
            t = toks[k]
            if t.is_op('*'):
                k += 1
                continue
            if t.kind != 'id':
                return False
            if t.val in TAG_WORDS:
                if k + 1 < b and toks[k + 1].kind == 'id':
                    saw_type = True
                    k += 2
                    continue
                return False
            if is_type_word(t.val):
                saw_type = True
                k += 1
                continue
            return False
        return saw_type

    def _paren_kind(self, toks, o, match):
        prev = toks[o - 1] if o > 0 else None
        if prev is not None and prev.kind == 'id':
            if prev.val in CONTROL_WORDS:
                return 'control'
            if prev.val == 'sizeof':
                return 'sizeof'
            if prev.val not in C_KEYWORDS and not is_type_word(prev.val):
                return 'call'
        c = match.get(o)
        if c is not None and c > o and self._is_type_list(toks, o + 1, c):
            return 'cast'
        return 'group'

    def _ends_operand(self, toks, i, match):
        """¿El token i cierra un operando? Decide si el operador que sigue es
        binario (a - b, a * b, a & b) o unario (-b, *p, &x)."""
        if i < 0:
            return False
        t = toks[i]
        if t.kind in ('num', 'str', 'chr'):
            return True
        if t.kind == 'id':
            if t.val in C_KEYWORDS or is_type_word(t.val):
                return False
            if i > 0 and toks[i - 1].kind == 'id' and toks[i - 1].val in TAG_WORDS:
                return False          # etiqueta de struct: struct Node *p
            return True
        if t.kind == 'op':
            if t.val == ']':
                return True
            if t.val in ('++', '--'):
                return self._ends_operand(toks, i - 1, match)
            if t.val == ')':
                o = match.get(i)
                if o is None:
                    return True
                return self._paren_kind(toks, o, match) in ('sizeof', 'call', 'group')
        return False

    def _is_cast(self, toks, o, match):
        if self._paren_kind(toks, o, match) != 'cast':
            return False
        c = match[o]
        if c + 1 >= len(toks):
            return False
        nxt = toks[c + 1]
        if nxt.kind in ('num', 'str', 'chr'):
            return True
        if nxt.kind == 'id':
            return nxt.val == 'sizeof' or nxt.val not in C_KEYWORDS
        return nxt.kind == 'op' and nxt.val in OPERAND_START_OPS

    def _check_tokens(self, toks, match, in_code):
        """Reglas que se ven token a token: palabras, funciones, operadores,
        casting y espacios. in_code es False para el cuerpo de un #define."""
        pending_q = 0
        brace = 0
        parens = []
        for i, t in enumerate(toks):
            v = t.val
            if t.kind == 'id':
                if v in C_KEYWORDS and v not in ALLOWED_KEYWORDS:
                    self.add(t.line, 'palabra-reservada',
                             f'"{v}" no está entre las palabras reservadas permitidas (§1.1).')
                elif v in FORBIDDEN_FUNCS:
                    self.add(t.line, 'funcion-prohibida', FORBIDDEN_FUNCS[v])
                elif LIB_TYPEDEF_RE.match(v):
                    self.add(t.line, 'typedef-biblioteca',
                             f'"{v}": no se usan typedefs de biblioteca; declarar con un tipo base (plan §3.2).')
                if (in_code and v == 'else' and i > 0 and toks[i - 1].is_op('}')
                        and toks[i - 1].line == t.line):
                    self.add(t.line, 'llave', 'else va en la línea siguiente a } (como en los ejemplos).')
                continue
            if t.kind == 'other':
                self.add(t.line, 'caracter', f'Carácter inesperado {v!r}.')
                continue
            if t.kind != 'op':
                continue
            if v in ('++', '--'):
                self.add(t.line, 'incremento',
                         f'{v} no es parte de los operadores permitidos (§1.2): escribir i = i {v[0]} 1.')
            elif v in COMPOUND_ASSIGN:
                self.add(t.line, 'asignacion-compuesta', f'{v} no está en §1.2: escribir x = x {v[:-1]} y.')
            elif v == '?':
                pending_q += 1
                self.add(t.line, 'ternario', '?: no está en §1.2: usar if/else.')
            elif v == ':':
                if pending_q:
                    pending_q -= 1
                else:
                    self.add(t.line, 'operador', '":" no está en §1.2 (etiqueta, case o campo de bits).')
            elif v in BITWISE_OPS:
                self.add(t.line, 'bitwise', f'{v} (bit a bit) no está en §1.2.')
            elif v == '&':
                if self._ends_operand(toks, i - 1, match):
                    self.add(t.line, 'bitwise',
                             '& binario (bit a bit) no está en §1.2; solo se permite el & de dirección.')
            elif v == '(':
                parens.append(self._paren_kind(toks, i, match))
                if self._is_cast(toks, i, match):
                    self.add(t.line, 'cast', 'Conversión forzada de tipo (casting): se debe evitar (§1.1).')
            elif v == ')':
                if parens:
                    parens.pop()
            elif v == '{':
                brace += 1
                if in_code and i > 0 and toks[i - 1].line < t.line:
                    self.add(t.line, 'llave', 'La llave { va al final de la línea que abre el bloque.')
            elif v == '}':
                brace -= 1
            elif v == ',':
                # Solo espacio horizontal: partir una llamada larga tras la coma es valido.
                if (in_code and brace > 0 and parens and parens[-1] == 'call'
                        and t.end < len(self.clean) and self.clean[t.end] in ' \t'):
                    self.add(t.line, 'coma', 'En una llamada, los argumentos van sin espacio tras la coma '
                                             '(como calloc(n,sizeof(int)) en los ejemplos).')
            if v in ALWAYS_BINARY or (v in MAYBE_BINARY and self._ends_operand(toks, i - 1, match)):
                if not (self._space_at(t.start - 1) and self._space_at(t.end)):
                    self.add(t.line, 'espacios', f'Falta un espacio entre los operandos y el operador {v} (§2).')

    # ------------------------------------------------- estructura del archivo
    def _function_name_index(self, a, b):
        """Si T[a:b] termina en 'Nombre(...)', devuelve el índice de Nombre."""
        T = self.T
        if b - 1 <= a or not T[b - 1].is_op(')'):
            return None
        o = self.match.get(b - 1)
        if o is None or o - 1 < a:
            return None
        name = T[o - 1]
        if name.kind != 'id' or name.val in C_KEYWORDS or is_type_word(name.val):
            return None
        return o - 1

    def _parse_structure(self):
        T = self.T
        n = len(T)
        i = 0
        while i < n:
            j = i
            depth = 0
            while j < n:
                t = T[j]
                if t.kind == 'op':
                    if t.val in ('(', '['):
                        depth += 1
                    elif t.val in (')', ']'):
                        depth -= 1
                    elif depth == 0 and t.val in (';', '{', '}'):
                        break
                j += 1
            if j >= n:
                self.add(T[i].line, 'sintaxis', 'Elemento sin terminar en el ámbito del archivo.')
                return
            t = T[j]
            if t.val == '}':
                self.add(t.line, 'sintaxis', 'Llave } sin abrir en el ámbito del archivo.')
                i = j + 1
                continue
            if t.val == '{':
                close = self.match.get(j)
                if close is None:
                    self.add(t.line, 'sintaxis', 'Llave { sin cerrar.')
                    return
                name_idx = self._function_name_index(i, j)
                if name_idx is not None:
                    self._handle_function(i, name_idx, j, close)
                    i = close + 1
                    continue
                if j - i == 2 and T[i].val in TAG_WORDS and T[i + 1].kind == 'id':
                    self._handle_struct(i, j, close)
                    k = close + 1
                    if k < n and T[k].is_op(';'):
                        i = k + 1
                        continue
                    self.add(T[close].line, 'global', 'Variable global declarada junto al struct: '
                                                      'evitarlas (§2); el plan las prohíbe.')
                else:
                    self.add(T[i].line if j > i else t.line, 'global',
                             'Variable global con valor inicial: evitarlas (§2); el plan las prohíbe.')
                k = close + 1
                while k < n and not T[k].is_op(';'):
                    k += 1
                i = k + 1
                continue
            if j == i:
                self.add(t.line, 'sintaxis', '";" suelto en el ámbito del archivo.')
            elif T[i].val == 'typedef':
                pass                    # ya informado como palabra reservada
            elif (self._function_name_index(i, j) is not None
                  and not any(T[k].is_op('=') for k in range(i, j))):
                self.add(T[i].line, 'prototipo', 'Prototipo de función: no deben definirse prototipos (§1.1); '
                                                 'definir la función antes de invocarla.')
            elif j - i == 2 and T[i].val in TAG_WORDS:
                self.add(T[i].line, 'prototipo', 'Declaración adelantada de struct: definir el struct completo.')
            else:
                self.add(T[i].line, 'global', 'Variable global: evitarlas (§2); el plan las prohíbe.')
            i = j + 1

    def _check_function_block(self, line):
        raw = self.raw
        k = line - 2
        if k < 0 or not BLOCK_CLOSE_RE.match(raw[k]):
            self.add(line, 'bloque-funcion', 'Falta el bloque de comentario /*, *, */ justo antes de la función.')
            return
        k -= 1
        while k >= 0 and BLOCK_LINE_RE.match(raw[k]):
            k -= 1
        if k < 0 or not BLOCK_OPEN_RE.match(raw[k]):
            self.add(line, 'bloque-funcion', 'El bloque antes de la función debe abrirse con "/*" solo en su línea.')
            return
        blanks = 0
        m = k - 1
        while m >= 0 and raw[m].strip() == '':
            blanks += 1
            m -= 1
        if blanks != 2:
            self.add(k + 1, 'lineas-blanco',
                     f'Se esperan 2 líneas en blanco antes del bloque de la función (hay {blanks}).')

    def _declarator_names(self, a, b):
        """Nombres declarados en T[a:b] (sin el ';'): (token, inicio, fin) de cada declarador."""
        T = self.T
        k = a
        while k < b:
            t = T[k]
            if t.kind == 'id' and t.val in TAG_WORDS:
                k += 2
                continue
            if t.kind == 'id' and (is_type_word(t.val) or (t.val in C_KEYWORDS and t.val != 'sizeof')):
                k += 1
                continue
            break
        names = []
        for x, y in split_commas(T, k, b, self.match):
            m = x
            while m < y and T[m].kind == 'op' and T[m].val in ('*', '('):
                m += 1
            if m < y and T[m].kind == 'id':
                names.append((T[m], x, y))
        return names

    def _param_name(self, a, b):
        T = self.T
        found = None
        k = a
        while k < b:
            t = T[k]
            if t.kind == 'id':
                if t.val in TAG_WORDS:
                    k += 2
                    continue
                if t.val not in C_KEYWORDS and not is_type_word(t.val):
                    found = t
            elif t.is_op('[') and k in self.match:
                k = self.match[k] + 1
                continue
            k += 1
        return found

    def _handle_function(self, start, name_idx, lb, rb):
        T = self.T
        name_tok = T[name_idx]
        name = name_tok.val
        self.defs.append((name_idx, name))
        self.items.append((T[start].line, 5 if name == 'main' else 4,
                           'main' if name == 'main' else f'la función {name}'))
        if name == 'main':
            ret = [t.val for t in T[start:name_idx]]
            if ret != ['int']:
                shown = ' '.join(ret) if ret else 'sin tipo'
                self.add(name_tok.line, 'main', f'main se define como int main (aquí: {shown}); '
                                                'void main y el int implícito no son C estándar.')
            if self.name.endswith('.h'):
                self.add(name_tok.line, 'main', 'main no va en una librería .h.')
        elif not PASCAL_RE.match(name):
            self.add(name_tok.line, 'nombre-funcion',
                     f'{name}: las funciones van en PascalCase (por ejemplo, InitMatrix).')
        self._check_function_block(T[start].line)
        o = self.match.get(lb - 1)
        if o is not None:
            for a, b in split_commas(T, o + 1, lb - 1, self.match):
                if b - a == 1 and T[a].val == 'void':
                    continue
                param = self._param_name(a, b)
                if param is not None and not LOWER_RE.match(param.val):
                    self.add(param.line, 'nombre-variable',
                             f'Parámetro {param.val}: las variables van en minúsculas.')
        line = T[lb].line
        if line < len(self.raw) and self.raw[line].strip() != '':
            self.add(line + 1, 'linea-blanco',
                     'Se espera una línea en blanco tras la llave que abre la función (como en los ejemplos).')
        self._parse_body(lb, rb)

    def _handle_struct(self, i, lb, rb):
        T = self.T
        tag = T[i + 1]
        self.items.append((T[i].line, 3, f'el struct {tag.val}'))
        if not PASCAL_RE.match(tag.val):
            self.add(tag.line, 'nombre-struct', f'struct {tag.val}: los ejemplos nombran los struct en PascalCase.')
        line = T[lb].line
        if line < len(self.raw) and self.raw[line].strip() != '':
            self.add(line + 1, 'linea-blanco',
                     'Se espera una línea en blanco tras la llave que abre el struct (como en los ejemplos).')
        k = lb + 1
        while k < rb:
            e = self._statement_end(k, rb - 1)
            for name_tok, x, y in self._declarator_names(k, e):
                if not LOWER_RE.match(name_tok.val):
                    self.add(name_tok.line, 'nombre-variable',
                             f'Campo {name_tok.val}: los campos van en minúsculas.')
            k = e + 1

    def _statement_end(self, k, last):
        """Índice del ';' que cierra la declaración que empieza en k (o el
        último índice antes de una llave que cierra el bloque)."""
        T = self.T
        depth = 0
        while k <= last:
            t = T[k]
            if t.kind == 'op':
                if t.val in ('(', '[', '{'):
                    depth += 1
                elif t.val in (')', ']', '}'):
                    if depth == 0:
                        return k - 1
                    depth -= 1
                elif t.val == ';' and depth == 0:
                    return k
            k += 1
        return last

    def _handle_local_declaration(self, a, end, depth, decl_phase):
        T = self.T
        line = T[a].line
        if depth > 1:
            self.add(line, 'declaracion-bloque', 'Variable declarada en un bloque interno: las locales se declaran '
                                                 'al comienzo de la función (§2).')
        elif not decl_phase:
            self.add(line, 'declaracion-medio', 'Declaración después de una instrucción: las locales se declaran '
                                                'al comienzo de la función (§2).')
        stop = end if T[end].is_op(';') else end + 1
        for name_tok, x, y in self._declarator_names(a, stop):
            if not LOWER_RE.match(name_tok.val):
                self.add(name_tok.line, 'nombre-variable',
                         f'Variable {name_tok.val}: las variables van en minúsculas.')
            m = x
            while m < y:
                t = T[m]
                if t.is_op('='):
                    self.add(t.line, 'inicializacion',
                             f'{name_tok.val} se inicializa al declararla: declarar sin valor y asignar '
                             'en el cuerpo (como en los ejemplos).')
                    break
                if t.is_op('[') and m in self.match:
                    c = self.match[m]
                    inner = T[m + 1:c]
                    if (not any(u.val == 'sizeof' for u in inner)
                            and any(u.kind == 'id' and not UPPER_RE.match(u.val) for u in inner)):
                        self.add(t.line, 'vla', f'{name_tok.val}: arreglo de largo variable en la pila; '
                                                'usar calloc (§4, plan §3.2).')
                    m = c + 1
                    continue
                m += 1

    def _parse_body(self, lb, rb):
        T = self.T
        depth = 0
        decl_phase = True
        last_decl_line = None
        first_stmt_line = None
        stmt_start = False
        paren = 0
        k = lb
        while k <= rb:
            t = T[k]
            v = t.val
            if t.is_op('{'):
                depth += 1
                stmt_start = True
                k += 1
                continue
            if t.is_op('}'):
                depth -= 1
                stmt_start = True
                k += 1
                continue
            if stmt_start and paren == 0:
                stmt_start = False
                if t.kind == 'id' and is_type_word(v):
                    end = self._statement_end(k, rb - 1)
                    self._handle_local_declaration(k, end, depth, decl_phase)
                    if depth == 1 and decl_phase:
                        last_decl_line = T[end].line
                    k = end + 1
                    stmt_start = True
                    continue
                if depth == 1 and decl_phase:
                    decl_phase = False
                    first_stmt_line = t.line
            if t.kind == 'id':
                nxt = T[k + 1] if k + 1 <= rb else None
                if (v == 'for' and nxt is not None and nxt.is_op('(') and k + 2 <= rb
                        and T[k + 2].kind == 'id' and is_type_word(T[k + 2].val)):
                    self.add(T[k + 2].line, 'declaracion-for',
                             'Declaración dentro de for (...): declarar al comienzo de la función (§2).')
                elif (nxt is not None and nxt.is_op('(') and v not in C_KEYWORDS and not is_type_word(v)
                      and not (k > 0 and (T[k - 1].val in TAG_WORDS or T[k - 1].is_op('.', '->')))):
                    self.calls.append((k, v, t.line))
            elif t.kind == 'op':
                if v == '(':
                    paren += 1
                elif v == ')':
                    paren -= 1
                elif v == ';' and paren == 0:
                    stmt_start = True
            k += 1
        if last_decl_line is not None and first_stmt_line is not None:
            between = self.raw[last_decl_line:first_stmt_line - 1]
            if not any(s.strip() == '' for s in between):
                self.add(first_stmt_line, 'linea-blanco', 'Se espera una línea en blanco entre las declaraciones '
                                                          'y la primera instrucción (como en los ejemplos).')

    def _check_item_order(self):
        best = 0
        best_desc = ''
        for line, rank, desc in sorted(self.items):
            if rank < best:
                self.add(line, 'orden-archivo', f'{desc} aparece después de {best_desc}: el orden es #include, '
                                                '#define, struct, funciones y main al final.')
            elif rank > best:
                best = rank
                best_desc = desc


class Auditor:
    """Revisa varios archivos y la regla de definir antes de invocar entre
    ellos, siguiendo los #include "..." locales."""

    def __init__(self):
        self.cache = {}

    def load(self, path):
        key = os.path.abspath(path)
        if key not in self.cache:
            with open(path, 'rb') as f:
                text = f.read().decode('utf-8', errors='replace')
            self.cache[key] = SourceFile(path, text)
        return self.cache[key]

    def included_defs(self, sf, seen=None):
        if seen is None:
            seen = {os.path.abspath(sf.path)}
        names = set()
        base = os.path.dirname(sf.path)
        for _, inc in sf.local_includes:
            p = os.path.join(base, inc)
            key = os.path.abspath(p)
            if key in seen or not os.path.isfile(p):
                continue
            seen.add(key)
            other = self.load(p)
            names.update(name for _, name in other.defs)
            names.update(self.included_defs(other, seen))
        return names

    def audit(self, paths):
        files = [self.load(p) for p in paths]
        for sf in files:
            self.included_defs(sf)
        known = set()
        for sf in list(self.cache.values()):
            known.update(name for _, name in sf.defs)
        for sf in files:
            defined = self.included_defs(sf)
            events = [(idx, 0, name, 0) for idx, name in sf.defs]
            events += [(idx, 1, name, line) for idx, name, line in sf.calls]
            for idx, kind, name, line in sorted(events):
                if kind == 0:
                    defined.add(name)
                elif name in known and name not in defined:
                    sf.add(line, 'orden', f'{name} se invoca antes de estar definida: definir cada función '
                                          'antes de invocarla, sin prototipos (§1.1, §2).')
        return files


def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            for name in sorted(os.listdir(p)):
                full = os.path.join(p, name)
                if os.path.isfile(full) and name.endswith(('.c', '.h')):
                    files.append(full)
        elif os.path.isfile(p):
            files.append(p)
        else:
            raise FileNotFoundError(p)
    return files


def plural(count, one, many):
    return f'{count} {one if count == 1 else many}'


def findings_of(sf):
    seen = set()
    out = []
    for line, rule, msg in sorted(sf.findings, key=lambda f: (f[0], f[1], f[2])):
        if (line, rule, msg) in seen:
            continue
        seen.add((line, rule, msg))
        out.append((line, RULES[rule][0], rule, msg))
    return out


def audit_and_report(paths, strict):
    try:
        files = collect_files(paths)
    except FileNotFoundError as e:
        print(f'No existe: {e}', file=sys.stderr)
        return 2
    if not files:
        print('No hay archivos .c ni .h que revisar en: ' + ', '.join(paths), file=sys.stderr)
        return 2
    errors = 0
    warnings = 0
    for sf in Auditor().audit(files):
        for line, level, rule, msg in findings_of(sf):
            print(f'{sf.path}:{line}: {level} [{rule}] {msg}')
            if level == 'error':
                errors += 1
            else:
                warnings += 1
    print(f'{plural(len(files), "archivo revisado", "archivos revisados")}: '
          f'{plural(errors, "error", "errores")} y {plural(warnings, "aviso", "avisos")}.')
    if errors or (strict and warnings):
        return 1
    return 0


def print_rules():
    for level in ('error', 'aviso'):
        print(f'{level}:')
        for rule, (lvl, desc) in RULES.items():
            if lvl == level:
                print(f'   {rule:22} {desc}')
    return 0


# ----------------------------------------------------------------- autoprueba
# Programa conforme a todas las reglas. Los literales y comentarios mencionan
# a propósito malloc, ++, casts y & para comprobar que no se revisan.
GOOD_SAMPLE = r'''/*****************************************************
 *
 * selftest.c : programa conforme para la autoprueba
 *              del auditor (no es parte del proyecto)
 *
 * Programmer: Maximiliano Correa Valdes
 *             Juan Valdebenito Sanhueza
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/

#include <stdio.h>
#include <stdlib.h>
#include <string.h>


#define FALSE 0
#define TRUE 1
#define NIL -1
#define SIZE 4


struct Cell {

   unsigned char state;
   int offsets[SIZE];
   struct Cell *next;
};


/*
 *
 */
void Usage(char *mess) {

   printf("\nUsage: %s n (n > 0); i++ malloc (int) a & b ? c : d\n",mess);
}


/*
 * Recursiva: se llama a ella misma (permitido)
 */
unsigned long Factorial(unsigned int n) {

   if (n <= 1)
      return 1;
   return n * Factorial(n - 1);
}


/*
 *
 */
unsigned long Sum(unsigned int *v, unsigned int n) {

   unsigned int i;
   unsigned long s;

   s = 0;
   for (i = 0; i < n; i = i + 1)
      s = s + v[i];
   return s;
}


/*
 *
 */
struct Cell *NewCell(unsigned char state) {

   struct Cell *c;
   int s;

   c = calloc(1,sizeof(struct Cell));
   if (c == NULL)
      return NULL;
   s = SIZE;
   c->state = state;
   c->offsets[0] = s;
   c->offsets[1] = -1;
   c->offsets[2] = 1;
   c->offsets[3] = -s;
   c->next = NULL;
   return c;
}


/*
 *
 */
int main(int argc, char **argv) {

   unsigned int n, i, *v;
   int top;
   char *end;
   struct Cell *c;
   float avg;

   if (argc != 2) {
      Usage(argv[0]);
      return 1;
   }
   n = strtoul(argv[1],&end,10);
   if (*end != '\0' || n == 0 || n >= 1000) {
      Usage(argv[0]);
      return 1;
   }
   v = calloc(n,sizeof(unsigned int));
   c = NewCell(TRUE);
   if (v == NULL || c == NULL) {
      free(v);
      free(c);
      return 2;
   }
   top = NIL;
   for (i = 0; i < n; i = i + 1)
      v[i] = i * 2 + 1;
   avg = Sum(v,n);
   avg = avg / n;
   /* malloc, i++, (float) x y a & b solo aparecen en comentarios */
   if (top == NIL && c->state == TRUE && strcmp(argv[0],"") != 0)
      printf("%lu %lu %f\n",Sum(v,n),Factorial(5),avg);
   else
      printf("-\n");
   free(v);
   free(c);
   return 0;
}
'''

STRUCT_END = '};\n\n\n/*\n *\n */\nvoid Usage'

# (regla esperada, descripción, texto original, reemplazo). El texto original
# debe aparecer exactamente una vez en GOOD_SAMPLE.
SELF_TEST_CASES = [
    # §1.1
    ('funcion-prohibida', 'malloc', '   v = calloc(n,sizeof(unsigned int));',
     '   v = malloc(n * sizeof(unsigned int));'),
    ('funcion-prohibida', 'realloc', '   free(v);\n   free(c);\n   return 0;',
     '   v = realloc(v,n);\n   free(v);\n   free(c);\n   return 0;'),
    ('funcion-prohibida', 'qsort', '   top = NIL;\n', '   qsort(v,n,sizeof(unsigned int),NULL);\n   top = NIL;\n'),
    ('funcion-prohibida', 'atoi', '   n = strtoul(argv[1],&end,10);', '   n = atoi(argv[1]);'),
    ('palabra-reservada', 'const', 'void Usage(char *mess) {', 'void Usage(const char *mess) {'),
    ('palabra-reservada', 'static', 'unsigned long Sum(', 'static unsigned long Sum('),
    ('palabra-reservada', 'double', '   float avg;', '   double avg;'),
    ('palabra-reservada', 'typedef', STRUCT_END, '};\n\n\ntypedef struct Cell Cell;\n\n\n/*\n *\n */\nvoid Usage'),
    ('palabra-reservada', 'switch/case', '   top = NIL;\n',
     '   switch (n) {\n   case 1:\n      break;\n   }\n   top = NIL;\n'),
    ('palabra-reservada', 'continue', '      s = s + v[i];', '      continue;'),
    ('cast', 'cast a float', '   avg = Sum(v,n);', '   avg = (float) Sum(v,n);'),
    ('cast', 'cast sobre calloc', '   c = calloc(1,sizeof(struct Cell));',
     '   c = (struct Cell *) calloc(1,sizeof(struct Cell));'),
    ('prototipo', 'prototipo', STRUCT_END, '};\n\n\nvoid Usage(char *mess);\n\n\n/*\n *\n */\nvoid Usage'),
    # §1.2
    ('incremento', '++', 'i < n; i = i + 1)\n      s = s + v[i];', 'i < n; i++)\n      s = s + v[i];'),
    ('incremento', '--', '   top = NIL;\n', '   top = NIL;\n   top--;\n'),
    ('asignacion-compuesta', '+=', '      s = s + v[i];', '      s += v[i];'),
    ('ternario', '?:', '   top = NIL;\n', '   top = argc > 2 ? 1 : NIL;\n'),
    ('bitwise', '& binario', '   avg = avg / n;\n', '   avg = avg / n;\n   n = n & 1;\n'),
    ('bitwise', '|', '   avg = avg / n;\n', '   avg = avg / n;\n   n = n | 1;\n'),
    ('bitwise', '^', '   avg = avg / n;\n', '   avg = avg / n;\n   n = n ^ 1;\n'),
    ('bitwise', '<<', '   avg = avg / n;\n', '   avg = avg / n;\n   n = n << 1;\n'),
    ('bitwise', '>>', '   avg = avg / n;\n', '   avg = avg / n;\n   n = n >> 1;\n'),
    # §2
    ('orden', 'llamada antes de la definición', 'void Usage(char *mess) {\n\n   printf(',
     'void Usage(char *mess) {\n\n   Sum(NULL,0);\n   printf('),
    ('declaracion-medio', 'declaración tras una instrucción', '   top = NIL;\n',
     '   top = NIL;\n   unsigned int late;\n'),
    ('declaracion-bloque', 'declaración en un bloque interno', '   if (argc != 2) {\n      Usage(argv[0]);',
     '   if (argc != 2) {\n      int k;\n\n      Usage(argv[0]);'),
    ('declaracion-for', 'declaración en for', '   for (i = 0; i < n; i = i + 1)\n      v[i] = i * 2 + 1;',
     '   for (int k = 0; k < 1; k = k + 1)\n      v[0] = 0;\n   for (i = 0; i < n; i = i + 1)\n'
     '      v[i] = i * 2 + 1;'),
    ('espacios', 'a+b', '      s = s + v[i];', '      s = s+v[i];'),
    ('espacios', 'a==b', '   if (c == NULL)\n', '   if (c==NULL)\n'),
    ('espacios', 'x=y', '   s = SIZE;', '   s=SIZE;'),
    ('sangria', 'sangría de 4', '   s = 0;', '    s = 0;'),
    ('tabulador', 'tabulador', '   s = 0;', '\ts = 0;'),
    ('global', 'variable global', STRUCT_END, '};\n\n\nunsigned int counter;\n\n\n/*\n *\n */\nvoid Usage'),
    ('vla', 'arreglo de largo variable', '   float avg;\n', '   float avg;\n   float tmp[n];\n'),
    # Plan §3.2
    ('inicializacion', 'escalar inicializado', '   unsigned long s;\n\n   s = 0;\n', '   unsigned long s = 0;\n\n'),
    ('inicializacion', 'arreglo inicializado', '   int top;\n', '   int top;\n   int w[2] = {1, 2};\n'),
    ('typedef-biblioteca', 'size_t', '   float avg;\n', '   float avg;\n   size_t k;\n'),
    ('cabecera-prohibida', 'stdbool.h', '#include <string.h>\n', '#include <string.h>\n#include <stdbool.h>\n'),
    ('preprocesador', '#ifndef', '#include <stdio.h>\n', '#ifndef SELFTEST\n#include <stdio.h>\n'),
    ('include-ruta', 'include con carpeta', '#include <string.h>\n',
     '#include <string.h>\n#include "../src/mazedef.h"\n'),
    ('macro-funcion', 'macro con parámetros', '#define SIZE 4\n', '#define SIZE 4\n#define SQ(x) x * x\n'),
    ('nombre-define', '#define en minúsculas', '#define SIZE 4\n', '#define SIZE 4\n#define maxn 10\n'),
    ('nombre-funcion', 'función en snake_case', 'unsigned long Sum(unsigned int *v',
     'unsigned long sum_values(unsigned int *v'),
    ('nombre-variable', 'variable con mayúscula', '   int top;\n', '   int Top;\n'),
    ('nombre-variable', 'parámetro con mayúscula', 'void Usage(char *mess) {', 'void Usage(char *Mess) {'),
    ('encabezado', 'sin bloque de encabezado', '/*****************************************************\n *\n * selftest.c',
     '/*\n *\n * selftest.c'),
    ('encabezado', 'nombre de archivo equivocado', ' * selftest.c : programa', ' * otro.c : programa'),
    ('encabezado', 'sin fecha', ' * Santiago de Chile, 7/12/2026', ' * Santiago de Chile'),
    ('encabezado', 'sin Programmer', ' * Programmer: Maximiliano', ' * Autor: Maximiliano'),
    ('bloque-funcion', 'función sin bloque', '/*\n * Recursiva: se llama a ella misma (permitido)\n */\n'
     'unsigned long Factorial', 'unsigned long Factorial'),
    ('main', 'void main', 'int main(int argc, char **argv) {', 'void main(int argc, char **argv) {'),
    ('main', 'main sin tipo', 'int main(int argc, char **argv) {', 'main(int argc, char **argv) {'),
    ('orden-archivo', '#define después de un struct', STRUCT_END,
     '};\n\n\n#define LATE 1\n\n\n/*\n *\n */\nvoid Usage'),
    ('orden-archivo', 'función después de main', '   return 0;\n}\n',
     '   return 0;\n}\n\n\n/*\n *\n */\nvoid Late(void) {\n\n   printf("x\\n");\n}\n'),
    # Avisos de estilo
    ('lineas-blanco', 'una sola línea en blanco antes del bloque', '}\n\n\n/*\n * Recursiva',
     '}\n\n/*\n * Recursiva'),
    ('linea-blanco', 'sin línea en blanco tras la llave', 'void Usage(char *mess) {\n\n   printf(',
     'void Usage(char *mess) {\n   printf('),
    ('linea-blanco', 'sin línea en blanco tras las declaraciones', '   unsigned long s;\n\n   s = 0;',
     '   unsigned long s;\n   s = 0;'),
    ('linea-blanco', 'struct sin línea en blanco', 'struct Cell {\n\n   unsigned char state;',
     'struct Cell {\n   unsigned char state;'),
    ('coma', 'espacio tras la coma en una llamada', '   avg = Sum(v,n);', '   avg = Sum(v, n);'),
    ('llave', '} else en la misma línea', '      return 2;\n   }\n',
     '      return 2;\n   } else {\n      top = 0;\n   }\n'),
    ('llave', 'llave sola en su línea', '   if (argc != 2) {\n', '   if (argc != 2)\n   {\n'),
    ('nombre-struct', 'struct en minúsculas', 'struct Cell {', 'struct cell {'),
    ('ascii', 'acento en un comentario', '(permitido)', '(permitido, también)'),
    ('caracter', 'carácter suelto', '   top = NIL;\n', '   top = NIL; @\n'),
]

MULTI_HEADER = '''/*****************************************************
 *
 * {name} : {desc}
 *
 * Programmer: Maximiliano Correa Valdes
 *
 * Santiago de Chile, 7/12/2026
 *
 ****************************************************/
'''

MULTI_FILES = {
    'selftest-def.h': MULTI_HEADER.format(name='selftest-def.h', desc='definiciones') + '''
#define LIMIT 10


struct Pair {

   unsigned int a;
   unsigned int b;
};
''',
    'selftest-oper.h': MULTI_HEADER.format(name='selftest-oper.h', desc='operaciones') + '''
#include "selftest-def.h"


/*
 *
 */
unsigned int AddPair(struct Pair *p) {

   return p->a + p->b;
}
''',
    'selftest-main.c': MULTI_HEADER.format(name='selftest-main.c', desc='programa') + '''
#include <stdio.h>
#include "selftest-oper.h"


/*
 *
 */
unsigned int Helper(void) {

   return LIMIT;
}


/*
 *
 */
int main() {

   struct Pair p;

   p.a = Helper();
   p.b = LIMIT;
   printf("%u\\n",AddPair(&p));
   return 0;
}
''',
}


def audit_texts(tmpdir, texts):
    """Escribe los archivos en tmpdir, los revisa y devuelve {nombre: hallazgos}."""
    paths = []
    for name, text in texts.items():
        path = os.path.join(tmpdir, name)
        with open(path, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        paths.append(path)
    files = Auditor().audit(paths)
    return {os.path.basename(sf.path): findings_of(sf) for sf in files}


def run_self_test():
    ok = 0
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        def report(passed, label, detail=''):
            nonlocal ok, total
            total += 1
            ok += passed
            print(f'{"OK   " if passed else "FALLA"} {label}{detail}')

        res = audit_texts(tmp, {'selftest.c': GOOD_SAMPLE})['selftest.c']
        report(not res, 'programa conforme: 0 errores y 0 avisos',
               ''.join(f'\n      línea {ln}: {lv} [{r}] {m}' for ln, lv, r, m in res))

        for rule, desc, old, new in SELF_TEST_CASES:
            count = GOOD_SAMPLE.count(old)
            if count != 1:
                report(False, f'[{rule}] {desc}', f': el texto original aparece {count} veces')
                continue
            try:
                res = audit_texts(tmp, {'selftest.c': GOOD_SAMPLE.replace(old, new)})['selftest.c']
            except Exception as e:                      # el auditor no debe caerse
                report(False, f'[{rule}] {desc}', f': excepción {e!r}')
                continue
            rules = sorted({r for _, _, r, _ in res})
            report(rule in rules, f'[{rule}] {desc}', '' if rule in rules else f': detectó {rules}')

        res = audit_texts(tmp, {'selftest.c': GOOD_SAMPLE.replace('\n', '\r\n')})['selftest.c']
        rules = sorted({r for _, _, r, _ in res})
        report(rules == ['crlf'], '[crlf] fines de línea CRLF', '' if rules == ['crlf'] else f': detectó {rules}')

        sub = os.path.join(tmp, 'multi')
        os.mkdir(sub)
        res = audit_texts(sub, MULTI_FILES)
        bad = {n: f for n, f in res.items() if f}
        report(not bad, 'cadena de inclusión def.h -> oper.h -> main.c: 0 hallazgos', f': {bad}' if bad else '')

        broken = dict(MULTI_FILES)
        broken['selftest-oper.h'] = broken['selftest-oper.h'].replace(
            '   return p->a + p->b;', '   return p->a + p->b + Helper();')
        res = audit_texts(sub, broken)
        rules = sorted({r for _, _, r, _ in res['selftest-oper.h']})
        report(rules == ['orden'], '[orden] oper.h invoca una función definida en main.c',
               '' if rules == ['orden'] else f': detectó {rules}')

    print(f'Autoprueba: {ok} de {total} casos correctos.')
    return 0 if ok == total else 1


def main(argv):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    strict = False
    paths = []
    for arg in argv[1:]:
        if arg == '--strict':
            strict = True
        elif arg == '--self-test':
            return run_self_test()
        elif arg == '--rules':
            return print_rules()
        elif arg in ('-h', '--help'):
            print(__doc__)
            return 0
        elif arg.startswith('-'):
            print(f'Opción desconocida: {arg}', file=sys.stderr)
            return 2
        else:
            paths.append(arg)
    if not paths:
        print(__doc__, file=sys.stderr)
        return 2
    return audit_and_report(paths, strict)


if __name__ == '__main__':
    sys.exit(main(sys.argv))
