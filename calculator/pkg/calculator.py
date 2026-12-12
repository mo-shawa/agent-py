from collections.abc import Callable

# Each operator has one precedence and one implementation.
OPERATORS: dict[str, tuple[int, Callable[[float, float], float]]] = {
    "+": (1, lambda a, b: a + b),
    "-": (1, lambda a, b: a - b),
    "*": (2, lambda a, b: a * b),
    "/": (2, lambda a, b: a / b),
}


class Calculator:
    def evaluate(self, expression: str) -> float | None:
        tokens = expression.split()
        if not tokens:
            return None

        values: list[float] = []
        pending: list[str] = []

        def apply_last() -> None:
            symbol = pending.pop()
            if len(values) < 2:
                raise ValueError(f"not enough operands for operator {symbol}")
            right = values.pop()
            left = values.pop()
            _, operation = OPERATORS[symbol]
            values.append(operation(left, right))

        for token in tokens:
            if token in OPERATORS:
                precedence, _ = OPERATORS[token]
                while pending and OPERATORS[pending[-1]][0] >= precedence:
                    apply_last()
                pending.append(token)
            else:
                try:
                    values.append(float(token))
                except ValueError as error:
                    raise ValueError(f"invalid token: {token}") from error

        while pending:
            apply_last()
        if len(values) != 1:
            raise ValueError("invalid expression")
        return values[0]
