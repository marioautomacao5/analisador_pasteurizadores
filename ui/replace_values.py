import math
import pandas as pd

def replace_values(df, rules):
    if not rules:
        raise ValueError('Ative pelo menos uma regra.')
    out = df.copy()
    original = pd.to_numeric(out['value'], errors='coerce').astype(float)
    processed = original.copy()
    for rule in rules:
        op, threshold, replacement = rule['operator'], float(rule['threshold']), float(rule['replacement'])
        if not all(map(math.isfinite, (threshold, replacement))):
            raise ValueError('Limites e substituições devem ser finitos.')
        if op not in ('lt', 'le', 'gt', 'ge', 'eq', 'ne'):
            raise ValueError('Operador inválido.')
        mask = getattr(original, op)(threshold) & original.notna()
        processed = processed.mask(mask, replacement)
    out['value'] = original
    out['processed'] = processed
    out['delta'] = processed - original
    return out
