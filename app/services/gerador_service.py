"""Geração controlada do programa C usado na avaliação automática."""

from dataclasses import dataclass
import json
import secrets
from typing import Any


class UnsupportedCSignatureError(ValueError):
    """Assinatura fora do subconjunto de C aprovado para avaliação."""


@dataclass(frozen=True)
class GeneratedCProgram:
    source_code: str
    total_cases: int
    result_marker: str


MAX_CAPTURED_STRING_BYTES = 4096
_FLOAT_TYPES = {"float", "double"}
_SCALAR_TYPES = {
    "int": "int",
    "long": "long",
    "float": "float",
    "double": "double",
    "char": "char",
    "bool": "bool",
    "string": "const char *",
}


def _c_type(type_name: str, *, parameter: bool = False) -> str:
    normalized = type_name.strip().lower()
    if normalized.endswith("[]"):
        if not parameter:
            raise UnsupportedCSignatureError("Retorno em vetor não é suportado.")
        base = normalized[:-2]
        if base not in _SCALAR_TYPES or base == "string":
            raise UnsupportedCSignatureError("Tipo de vetor não suportado.")
        return _SCALAR_TYPES[base]

    if normalized not in _SCALAR_TYPES:
        raise UnsupportedCSignatureError("Tipo de C não suportado.")
    return _SCALAR_TYPES[normalized]


def _literal(value: Any, type_name: str) -> str:
    normalized = type_name.strip().lower()

    # Vetores numéricos, char[] e texto
    if normalized.endswith("[]"):
        base = normalized[:-2]
        if base == "char" and isinstance(value, str):
            # String em char[]: compound literal mutável na stack com \0 (C99)
            return f"(char[]){{{json.dumps(value, ensure_ascii=False)}}}"
        if isinstance(value, list):
            items = ", ".join(_literal(item, base) for item in value)
            return f"({_c_type(base)}[]){{{items}}}"
        raise UnsupportedCSignatureError("Valor de vetor inválido.")

    if normalized == "string":
        if not isinstance(value, str):
            raise UnsupportedCSignatureError("Valor string inválido.")
        # Em C99, compound literal mutável na stack para texto
        return f"(char[]){{{json.dumps(value, ensure_ascii=False)}}}"

    if normalized == "bool":
        if not isinstance(value, bool):
            raise UnsupportedCSignatureError("Valor booleano inválido.")
        return "true" if value else "false"

    if normalized in {"int", "long"}:
        if not isinstance(value, int) or isinstance(value, bool):
            raise UnsupportedCSignatureError("Valor inteiro inválido.")
        return str(value)

    if normalized in _FLOAT_TYPES:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise UnsupportedCSignatureError("Valor decimal inválido.")
        return repr(float(value))

    if normalized == "char":
        if not isinstance(value, str) or len(value) != 1:
            raise UnsupportedCSignatureError("Valor char inválido.")
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        if ord(value) < 32 or ord(value) == 127:
            escaped = f"\\x{ord(value):02x}"
        return f"'{escaped}'"

    raise UnsupportedCSignatureError("Tipo de C não suportado.")


def _codigo_captura_retorno(retorno_tipo: str) -> str:
    """Serializa got; texto usa hexadecimal para não conflitar com printf do aluno."""
    if retorno_tipo in {"int", "long"}:
        fmt = "%ld" if retorno_tipo == "long" else "%d"
        return f'printf("{fmt}", got);'

    if retorno_tipo == "bool":
        return 'fputs(got ? "true" : "false", stdout);'

    if retorno_tipo in _FLOAT_TYPES:
        prec = 9 if retorno_tipo == "float" else 17
        return (
            f'if (isnan(got)) fputs("\\"NaN\\"", stdout);\n'
            f'        else if (isinf(got)) fputs(got < 0 ? "\\"-Infinity\\"" : "\\"Infinity\\"", stdout);\n'
            f'        else printf("%.{prec}g", (double) got);'
        )

    if retorno_tipo == "char":
        return 'printf("x:%02x", (unsigned int)(unsigned char) got);'

    # Retorno string (captura segura com limitação de tamanho e hex)
    return (
        f'if (got == NULL) fputs("null", stdout);\n'
        f'        else {{\n'
        f'            size_t len = 0;\n'
        f'            while (len <= {MAX_CAPTURED_STRING_BYTES} && got[len] != \'\\0\') len++;\n'
        f'            if (len > {MAX_CAPTURED_STRING_BYTES}) fputs("TRUNCATED", stdout);\n'
        f'            else {{\n'
        f'                fputs("x:", stdout);\n'
        f'                for (size_t i = 0; i < len; i++) printf("%02x", (unsigned int)(unsigned char) got[i]);\n'
        f'            }}\n'
        f'        }}'
    )


def _condicao_aprovacao(retorno_tipo: str) -> str:
    if retorno_tipo == "string":
        return "got != NULL && strcmp(got, expected) == 0"
    if retorno_tipo in _FLOAT_TYPES:
        return "fabs((double) got - (double) expected) <= 0.0001"
    return "got == expected"


def _gerar_bloco_caso(
    index: int,
    entries: list[Any],
    expected: Any,
    nome_func: str,
    parametros: list[dict[str, Any]],
    return_type_c: str,
    retorno_norm: str,
    marker: str,
) -> str:
    args = ", ".join(
        _literal(val, param["tipo"])
        for val, param in zip(entries, parametros, strict=True)
    )
    expected_lit = _literal(expected, retorno_norm)
    condition = _condicao_aprovacao(retorno_norm)
    capture_code = _codigo_captura_retorno(retorno_norm)

    return f"""    // --- Caso {index} ---
    {{
        {return_type_c} got = {nome_func}({args});
        {return_type_c} expected = {expected_lit};
        bool approved = ({condition});
        printf("\\n{marker}CASE|{index}|%d|", approved ? 1 : 0);
        {capture_code}
        printf("\\n");
        fflush(stdout);
    }}"""


def gerar_programa_teste(
    funcao: dict[str, Any],
    casos_teste: list[dict[str, Any]],
    codigo_aluno: str,
) -> GeneratedCProgram:
    """Gera C99 legível e estruturado com marcador seguro para o Judge0."""
    nome = funcao.get("nome") or funcao.get("nome_funcao")
    retorno = funcao.get("tipo_retorno") or funcao.get("tipoRetorno") or funcao.get("retorno")
    parametros = funcao.get("parametros", [])

    if not isinstance(nome, str) or not nome.isidentifier() or not isinstance(retorno, str):
        raise UnsupportedCSignatureError("Assinatura de função inválida.")

    retorno_norm = retorno.strip().lower()
    return_type_c = _c_type(retorno_norm)

    declarations = []
    for param in parametros:
        p_name, p_type = param.get("nome"), param.get("tipo")
        if not isinstance(p_name, str) or not p_name.isidentifier() or not isinstance(p_type, str):
            raise UnsupportedCSignatureError("Parâmetro inválido.")
        norm_p = p_type.strip().lower()
        if norm_p == "string":
            # Parâmetro de texto é exposto como char[] no protótipo para o aluno
            declarations.append(f"char {p_name}[]")
        else:
            suffix = "[]" if norm_p.endswith("[]") else ""
            declarations.append(f"{_c_type(norm_p, parameter=True)} {p_name}{suffix}")

    assinatura_params = ", ".join(declarations) or "void"
    marker = f"__CODELAB_RESULT_{secrets.token_hex(16)}__"
    blocos_casos = []

    for idx, case in enumerate(casos_teste):
        entries = case.get("entradas", case.get("inputs"))
        expected = case.get("retorno_esperado", case.get("retornoEsperado", case.get("output_esperado")))
        if not isinstance(entries, list) or len(entries) != len(parametros):
            raise UnsupportedCSignatureError("Entradas incompatíveis com a assinatura.")

        blocos_casos.append(
            _gerar_bloco_caso(
                idx, entries, expected, nome, parametros, return_type_c, retorno_norm, marker
            )
        )

    corpo_main = "\n".join(blocos_casos)

    source_code = f"""#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>
#include <ctype.h>

{return_type_c} {nome}({assinatura_params});

#line 1
{codigo_aluno}

int main(void) {{
{corpo_main}
    return 0;
}}
"""
    return GeneratedCProgram(source_code, len(casos_teste), marker)