"""Конверсия цен: за N штук, в алмазных блоках, обратные функции.

Все цены в API — в алмазах за ОДИН предмет.
1 алмазный блок = 9 алмазов (Minecraft).
По умолчанию N = 64 (стак).
"""

from typing import Union

Number = Union[int, float]

DIAMONDS_PER_BLOCK = 9
DEFAULT_STACK = 64


# ---------- Цена за N штук ----------

def price_per_n(price_per_item: Number, n: int = DEFAULT_STACK) -> float:
    """Цена за N штук (по умолчанию стак = 64).

    >>> price_per_n(0.5)            # за стак
    32.0
    >>> price_per_n(0.5, n=1)       # за 1 шт
    0.5
    """
    return price_per_item * n


def price_per_stack(price_per_item: Number, stack_size: int = DEFAULT_STACK) -> float:
    """То же, что price_per_n, с явным именем."""
    return price_per_item * stack_size


def diamonds_for_items(price_per_item: Number, count: int) -> float:
    """Сколько алмазов нужно на count штук."""
    return price_per_item * count


def per_item_from_n(price_for_n: Number, n: int = DEFAULT_STACK) -> float:
    """Обратное: цена за 1 штуку, если известно за N штук."""
    if n == 0:
        raise ValueError("n должно быть ненулевым")
    return price_for_n / n


def items_per_diamond(price_per_item: Number) -> float:
    """Сколько предметов купишь на 1 алмаз. inf, если цена 0."""
    if price_per_item == 0:
        return float("inf")
    return 1.0 / price_per_item


# ---------- Алмазные блоки ----------

def price_to_diamond_blocks(diamonds: Number) -> float:
    """Алмазы -> алмазные блоки (делит на 9)."""
    return diamonds / DIAMONDS_PER_BLOCK


def blocks_to_diamonds(blocks: Number) -> float:
    """Алмазные блоки -> алмазы (умножает на 9)."""
    return blocks * DIAMONDS_PER_BLOCK


def price_per_n_in_blocks(price_per_item: Number, n: int = DEFAULT_STACK) -> float:
    """Цена за N штук в алмазных блоках."""
    return price_to_diamond_blocks(price_per_n(price_per_item, n))


def per_item_from_blocks(blocks_for_item: Number) -> float:
    """Обратное: цена за 1 предмет в алмазах из цены в блоках."""
    return blocks_to_diamonds(blocks_for_item)


# ---------- Форматирование ----------

def format_price(diamonds: Number, decimals: int = 4) -> str:
    """Человекочитаемая цена в алмазах."""
    return f"{diamonds:.{decimals}f} алм."


def format_price_blocks(diamonds: Number, decimals: int = 4) -> str:
    """Человекочитаемая цена в алмазных блоках."""
    return f"{price_to_diamond_blocks(diamonds):.{decimals}f} бл."


def format_per_n(price_per_item: Number, n: int = DEFAULT_STACK,
                 decimals: int = 4) -> str:
    """'1 стак = X алм.' / 'за N шт = X алм.'."""
    label = "стак" if n == DEFAULT_STACK else f"{n} шт"
    return f"за {label}: {price_per_n(price_per_item, n):.{decimals}f} алм."