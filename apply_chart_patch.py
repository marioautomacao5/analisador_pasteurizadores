"""Run from project root; preserve existing page code and back it up."""
import ast
from pathlib import Path
import shutil
import tokenize

PAGES = ['alignment','batch_detection','calculus','cleansing','golden_batch','multi_tools','operations','signals','value_search']

def transform(source):
    tree=ast.parse(source)
    lines=source.splitlines(keepends=True)
    edits=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=='st' and node.func.attr=='plotly_chart':
            f=node.func
            edits.append((f.lineno-1,f.col_offset,f.end_col_offset))
    for row,a,b in sorted(edits,reverse=True):
        raw=lines[row].encode('utf-8');lines[row]=(raw[:a]+b'interactive_chart'+raw[b:]).decode('utf-8')
    result=''.join(lines)
    if edits and 'from ui.chart_controls import interactive_chart' not in result:
        # insert after imports (including any future imports)
        imports=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))]
        pos=imports[-1].end_lineno if imports else 0
        lines=result.splitlines(keepends=True);lines.insert(pos,'from ui.chart_controls import interactive_chart\n');result=''.join(lines)
    ast.parse(result)
    return result,len(edits)

def main():
    plans=[]
    for name in PAGES:
        p=Path('ui/pages')/(name+'.py')
        with tokenize.open(p) as f: source=f.read()
        result,count=transform(source);plans.append((p,result,count))
    for p,result,count in plans:
        if count:
            backup=p.with_suffix('.py.pre_chart_patch')
            if not backup.exists(): shutil.copy2(p,backup)
            p.write_text(result,encoding='utf-8')
        print(f'{p}: {count} chamadas atualizadas')
    print('Total:',sum(x[2] for x in plans))
if __name__=='__main__':main()
