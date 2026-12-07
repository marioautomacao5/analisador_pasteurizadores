"""Plotly charts with browser-side per-trace controls."""
import html
import json
import plotly.io as pio
from plotly.offline import get_plotlyjs
from streamlit.components.v1 import html as component_html


def interactive_chart(fig, use_container_width=True, **kwargs):
    spec = pio.to_json(fig).replace('<', r'\u003c')
    config = {'responsive': True, 'displaylogo': False}
    config.update(kwargs.get('config') or {})
    cfg = json.dumps(config).replace('<', r'\u003c')
    height = int(fig.layout.height or 450)
    n = len(fig.data)
    controls_height = min(180, max(48, n * 32 + 40))
    js = get_plotlyjs()
    document = '''<!doctype html><html><head><meta charset="utf-8"><style>
    body{margin:0;font:14px Arial,sans-serif;color:#e8eef2;background:#101820} #controls{display:flex;flex-wrap:wrap;gap:8px;max-height:150px;overflow:auto;padding:6px} .series{display:flex;align-items:center;gap:5px;border:1px solid #456071;border-radius:5px;padding:3px 6px} button{cursor:pointer;background:#263b49;color:#fff;border:1px solid #456071;border-radius:4px;padding:5px} input[type=color]{width:28px;height:24px;padding:0;border:0;cursor:pointer} #toolbar{display:flex;gap:6px;padding:4px} </style></head><body>
    <div id="chart"></div><div id="toolbar"><button id="all">Exibir todas</button><button id="none">Ocultar todas</button><button id="reset">Restaurar padrão</button></div><div id="controls"></div>
    <script>''' + js + '''</script><script>
    const spec = ''' + spec + '''; const config = ''' + cfg + ''';
    const gd=document.getElementById('chart'); const controls=document.getElementById('controls');
    const palette=['#636efa','#ef553b','#00cc96','#ab63fa','#ffa15a','#19d3f3','#ff6692','#b6e880'];
    spec.layout=spec.layout||{}; spec.layout.height=''' + str(height) + '''; spec.layout.showlegend=true;
    spec.data.forEach((t,i)=>{if(t.showlegend===false)t.showlegend=true;if(!t.name)t.name=spec.layout.title?.text||'Série '+(i+1);});
    const initial=JSON.parse(JSON.stringify(spec.data));
    function color(v,fallback){if(typeof v!=='string')return fallback;const c=document.createElement('canvas').getContext('2d');c.fillStyle=fallback;c.fillStyle=v;return /^#[0-9a-f]{6}$/i.test(c.fillStyle)?c.fillStyle:fallback;}
    Plotly.newPlot(gd,spec.data,spec.layout,config).then(()=>{
      const rows=[];
      function sync(){rows.forEach((r,i)=>{r.checked=gd.data[i].visible!==false&&gd.data[i].visible!=='legendonly';});}
      gd.data.forEach((t,i)=>{const row=document.createElement('label');row.className='series';const check=document.createElement('input');check.type='checkbox';rows.push(check);const picker=document.createElement('input');picker.type='color';picker.title='Alterar cor de '+t.name;picker.value=color(t.line?.color||t.marker?.color||gd._fullData[i]?.line?.color||gd._fullData[i]?.marker?.color,palette[i%palette.length]);const originalColor=picker.value;const name=document.createElement('span');name.textContent=t.name;row.append(check,picker,name);controls.append(row);
      check.onchange=()=>Plotly.restyle(gd,{visible:check.checked?true:'legendonly'},[i]);
      picker.oninput=()=>{const type=t.type||'scatter';const update={};if(type==='scatter'||type==='scattergl'){update['line.color']=picker.value;update['marker.color']=picker.value;}else if(type==='bar'||type==='box'||type==='violin'||type==='histogram'){update['marker.color']=picker.value;if(type==='box'||type==='violin')update['line.color']=picker.value;}else{return;}Plotly.restyle(gd,update,[i]);};
      picker.dataset.original=originalColor; if(!['scatter','scattergl','bar','box','violin','histogram'].includes(t.type||'scatter'))picker.disabled=true;
      });
      gd.on('plotly_restyle',sync);sync();
      document.getElementById('all').onclick=()=>Plotly.restyle(gd,{visible:true});
      document.getElementById('none').onclick=()=>Plotly.restyle(gd,{visible:'legendonly'});
      document.getElementById('reset').onclick=()=>Plotly.react(gd,JSON.parse(JSON.stringify(initial)),spec.layout,config).then(()=>{controls.querySelectorAll('input[type=color]').forEach(p=>p.value=p.dataset.original);sync();});
    });</script></body></html>'''
    component_html(document, height=height+controls_height+30, scrolling=True)
