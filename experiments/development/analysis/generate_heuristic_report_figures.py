"""Figuras da entrega 4 a partir dos CSVs existentes; não executa heurísticas."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from generate_best_schedule_figure import posicao_hora, DIAS

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'experiments/development/analysis/figures'
OUT.mkdir(exist_ok=True)
BASE = ROOT / 'experiments/development/heuristic_h2/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087/horarios.csv'
FINAL = ROOT / 'experiments/development/local_search/runs/P1-2-3-4-5-6-7_h2_k15_n15_custo_20261121_103346_812087_relocate_swap_20261122_092942_357112/horarios.csv'

def read(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))

def save(fig, name):
    for suffix in ('png', 'svg'):
        fig.savefig(OUT / f'{name}.{suffix}', dpi=300, bbox_inches='tight', facecolor='white')
    plt.close(fig)

def schedule():
    initial, final = read(BASE), read(FINAL)
    assert len(initial) == len(final) == 66
    old = {(r['codigo_disciplina'], r['periodo'], r['turma'], r['dia'], r['hora']) for r in initial}
    new = {(r['codigo_disciplina'], r['periodo'], r['turma'], r['dia'], r['hora']) for r in final}
    print('Encontros modificados:', len(new-old))
    codes = sorted({r['codigo_disciplina'] for r in final})
    colors = {code: plt.get_cmap('tab20')(i % 20) for i, code in enumerate(codes)}
    for part, periods in enumerate(([1,2,3,4], [5,6,7]), 1):
        fig, axes = plt.subplots(2,2,figsize=(10.7,10.9),facecolor='white')
        for ax, period in zip(axes.flat, periods):
            ax.set_xlim(0,5); ax.set_ylim(posicao_hora(19),0)
            ax.set_xticks([x+.5 for x in range(5)], DIAS, fontsize=8)
            ax.tick_params(axis='x',labeltop=True,labelbottom=False,length=0)
            hours=list(range(7,12))+list(range(13,20))
            ax.set_yticks([posicao_hora(h) for h in hours],[f'{h:02d}h' for h in hours],fontsize=7)
            ax.tick_params(axis='y',length=0)
            ax.set_title(f'{period}º período',loc='left',fontsize=11,weight='bold',pad=22)
            for x in range(6): ax.axvline(x,color='#dce2e7',lw=.7,zorder=0)
            for h in hours: ax.axhline(posicao_hora(h),color='#e7ebee',lw=.7,zorder=0)
            ax.axhspan(5,5.55,color='#f2f4f5',zorder=0)
            for r in (x for x in final if int(x['periodo'])==period):
                code=r['codigo_disciplina']; day=int(r['dia']); hour=int(r['hora'])
                moved=(code,r['periodo'],r['turma'],r['dia'],r['hora']) not in old
                ax.add_patch(Rectangle((day-1+.025,posicao_hora(hour)+.025),.95,1.95,
                    facecolor=colors[code],edgecolor='#bc3f37' if moved else '#61717d',lw=2.2 if moved else .6,zorder=2))
                ax.text(day-.5,posicao_hora(hour)+1,f"{code}\nT{r['turma']}",ha='center',va='center',fontsize=7.1,color='#17232b',zorder=3)
        for ax in list(axes.flat)[len(periods):]: ax.axis('off')
        fig.suptitle('Grade H2 melhorada · sete períodos',fontsize=15,weight='bold',y=.99)
        fig.text(.5,.955,'N=15, K=15, seleção por custo · relocate_swap · objetivo 55,75',ha='center',fontsize=9)
        fig.text(.5,.012,'Cada bloco: dois tempos de 50 min · contorno vermelho: encontro em horário alterado',ha='center',fontsize=8)
        fig.subplots_adjust(left=.07,right=.99,top=.90,bottom=.05,wspace=.16,hspace=.33)
        save(fig,f'heuristic_h2_schedule_part_{part}')

def local_improvement():
    rows=read(ROOT/'experiments/development/local_search/comparisons/results.csv')
    experiment='20261122_092942_360854'
    expected=[('H1','P1-2-3','relocate',18.5,14.5),('H1','P1-2-3-4-5-6-7','swap',67.55,61.333333333333336),('H2','P1-2-3-4-5-6-7','relocate_swap',56,55.75)]
    data=[]
    for h,inst,strat,a,b in expected:
        matches=[r for r in rows if r['id_experimento']==experiment and r['heuristica']==h and r['instancia']==inst and r['estrategia']==strat]
        assert len(matches)==1 and abs(float(matches[0]['objetivo_inicial'])-a)<1e-8 and abs(float(matches[0]['objetivo_final'])-b)<1e-8
        data.append((h,inst,strat,a,b))
    fig,ax=plt.subplots(figsize=(8.3,4.2),layout='constrained')
    labels=[f'{h} · {3 if inst=="P1-2-3" else 7} períodos\n{strat}' for h,inst,strat,_,_ in data]
    x=list(range(3)); width=.34
    bars1=ax.bar([v-width/2 for v in x],[r[3] for r in data],width,color='#7f9fb6',label='Inicial')
    bars2=ax.bar([v+width/2 for v in x],[r[4] for r in data],width,color='#2f7774',label='Final')
    for bars in (bars1,bars2): ax.bar_label(bars,labels=[f'{p.get_height():.2f}'.replace('.',',') for p in bars],padding=3,fontsize=8)
    for i,r in enumerate(data): ax.text(i,max(r[3],r[4])+6,f'−{(r[3]-r[4])/r[3]*100:.2f}%'.replace('.',','),ha='center',fontsize=9,weight='bold')
    ax.set_ylim(0,79);ax.set_xticks(x,labels,fontsize=8);ax.set_ylabel('Função objetivo (penalização)')
    ax.grid(axis='y',color='#e2e7eb');ax.set_axisbelow(True);ax.legend(frameon=False,ncol=2)
    save(fig,'heuristic_local_improvement')

def calibration():
    rows=[r for r in read(ROOT/'experiments/development/heuristic_h2/metrics.csv') if r['periodos']=='1 2 3 4 5 6 7' and r['status_validacao']=='valida']
    fig,ax=plt.subplots(figsize=(8.3,4.8),layout='constrained')
    for method,color,marker in [('H2 - sem diversidade','#2f7774','o'),('H2 - com diversidade','#bc6d37','s')]:
        subset=[r for r in rows if r['metodo']==method]
        ax.scatter([float(r['tempo_segundos']) for r in subset],[float(r['objetivo']) for r in subset],c=color,marker=marker,s=55,label='Custo' if 'sem' in method else 'Diversidade',zorder=3)
    for r in rows:
        key=(r['candidatos'],r['k'])
        if key in [('15','15'),('10','10'),('30','3')] or (key==('20','2') and r['metodo']=='H2 - com diversidade'):
            offset=(-72,7) if key==('15','15') else (5,7)
            ax.annotate(f"N={r['candidatos']}, K={r['k']}",(float(r['tempo_segundos']),float(r['objetivo'])),xytext=offset,textcoords='offset points',fontsize=7)
    ax.set_xlabel('Tempo de construção (s)');ax.set_ylabel('Função objetivo (penalização)')
    ax.set_title('Calibração da H2 · instância de sete períodos',fontsize=12)
    ax.grid(color='#e2e7eb');ax.set_axisbelow(True);ax.legend(frameon=False)
    save(fig,'heuristic_h2_calibration')

if __name__=='__main__':
    schedule();local_improvement();calibration()
