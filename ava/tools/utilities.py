import ast
import math
import operator
import re

from ..registry import Failure, Text


def calculate(expression):
    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Pow: operator.pow,
        ast.Mod: operator.mod,
        ast.USub: operator.neg,
        ast.UAdd: operator.pos,
    }

    def solve(node):
        if isinstance(node, ast.Constant) and type(node.value) in (float, int):
            value = node.value
        elif isinstance(node, ast.UnaryOp) and type(node.op) in operators:
            value = operators[type(node.op)](solve(node.operand))
        elif isinstance(node, ast.BinOp) and type(node.op) in operators:
            a, b = solve(node.left), solve(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 50:
                raise Failure("Exposant trop grand.")
            value = operators[type(node.op)](a, b)
        else:
            raise Failure("Opération interdite.")
        if isinstance(value, complex) or not math.isfinite(value) or abs(value) > 1e100:
            raise Failure("Résultat hors limites.")
        return value

    return solve(ast.parse(expression.replace(",", ".").replace("^", "**"), mode="eval").body)


def install(reg):
    @reg.tool(parallel=True)
    def calcul(expression: Text):
        """Calcul arithmétique numérique, syntaxe + - * / ^ %."""
        return str(calculate(expression))

    @reg.tool(parallel=True)
    def convertir(valeur: float, source: Text, cible: Text):
        """Convertir une quantité physique. Utiliser les symboles Pint pour source et cible (km, m, s, min, h, kg, degC)."""
        if not all(re.fullmatch(r"[a-zA-Z0-9°/ ]{1,25}", s) for s in (source, cible)):
            raise Failure("Unité non reconnue.")
        import pint

        u = pint.UnitRegistry()
        result = u.Quantity(valeur, source).to(cible)
        return f"{result.magnitude:.8g} {cible}"
