"""Mode-scoped item predicates compiled from reviewable Boolean formulas."""
import ast
from .data import ITEMS
from .requirements import RULES

ITEM_BY_GAME_ID = {(r['gamemode'], r['item_index']): r['location_name'] for r in ITEMS}
ALIASES = {
    0: {'run': 0, 'wall': 1, 'heels': 2, 'red': 4, 'purple': 5,
        'green': 6, 'yellow': 7, 'gears': 8},
    1: {'ladder': 0, 'grenade': 1, 'boots': 2, 'pinwheel': 4, 'wrath': 6,
        'red': 64, 'purple': 65, 'green': 66, 'yellow': 67},
}
EXPANSIONS = {
    'all_orbs': 'red and purple and green and yellow',
    'gate1': 'purple and (wall or time1)',
    'gate2': 'time3 and red and purple',
}
EASY_EXPANSIONS = {
    'easy_platform': '(time2 and wall) or (run and gears)',
    'easy_short': 'time2 or (run and gears)',
    'easy_long': 'wall and run and gears',
}


def compile_rule(formula, mode, player, easy=False):
    """Compile only names, Boolean constants, AND and OR; never execute code."""
    def compile_node(node):
        if isinstance(node, ast.Constant) and type(node.value) is bool:
            return lambda state: node.value
        if isinstance(node, ast.BoolOp):
            predicates = tuple(compile_node(n) for n in node.values)
            if isinstance(node.op, ast.And):
                return lambda state: all(p(state) for p in predicates)
            if isinstance(node.op, ast.Or):
                return lambda state: any(p(state) for p in predicates)
        if isinstance(node, ast.Name):
            token = node.id
            if token in EXPANSIONS:
                return compile_node(ast.parse(EXPANSIONS[token], mode='eval').body)
            if token in EASY_EXPANSIONS:
                if not easy:
                    return lambda state: True
                return compile_node(ast.parse(EASY_EXPANSIONS[token], mode='eval').body)
            if token.startswith('time') and token[4:].isdigit() and mode == 0:
                minimum = int(token[4:])
                names = tuple(ITEM_BY_GAME_ID[(0, i)] for i in range(22, 32))
                # Count distinct grants; repeats do not increase time capacity.
                return lambda state: sum(state.has(n, player) for n in names) >= minimum
            if token.startswith('mana') and token[4:].isdigit() and mode == 1:
                minimum = int(token[4:])
                names = tuple(ITEM_BY_GAME_ID[(1, i)] for i in range(22, 32))
                return lambda state: sum(state.has(n, player) for n in names) >= minimum
            if token in ALIASES[mode]:
                name = ITEM_BY_GAME_ID[(mode, ALIASES[mode][token])]
                return lambda state: state.has(name, player)
        raise ValueError(f'Invalid logic token for mode {mode}: {ast.dump(node)}')
    return compile_node(ast.parse(formula, mode='eval').body)


def rule_for_record(record, player, easy=False):
    return compile_rule(RULES[record['location_name']], record['gamemode'], player, easy)
