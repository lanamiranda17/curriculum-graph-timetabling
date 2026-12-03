"""Revisa o DOCX da entrega 4 preservando estilos; lê o original, gera outro arquivo."""
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from lxml import etree
from PIL import Image

ROOT=Path(__file__).resolve().parents[3]
SRC=ROOT/'docs/deliverables/Relatorio_Entrega_4_Heuristicas_Busca_Local.docx'
DST=ROOT/'docs/deliverables/Relatorio_Entrega_4_Heuristicas_Busca_Local_Revisado.docx'
FIG=ROOT/'experiments/development/analysis/figures'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
WP='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'
A='http://schemas.openxmlformats.org/drawingml/2006/main'
PIC='http://schemas.openxmlformats.org/drawingml/2006/picture'
PR='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'
Q=lambda n: '{'+W+'}'+n

def text_el(node): return ''.join(x.text or '' for x in node.iter(Q('t')))
def set_text(p,s):
    for x in list(p):
        if x.tag!=Q('pPr'):p.remove(x)
    run=etree.SubElement(p,Q('r')); t=etree.SubElement(run,Q('t'));t.text=s
    if s.startswith(' '):t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
def para_from(template,s):
    p=deepcopy(template);set_text(p,s);return p

def set_table(tbl, rows):
    old=tbl.findall(Q('tr'));head=deepcopy(old[0]);body=deepcopy(old[1])
    for tr in old:tbl.remove(tr)
    for idx,vals in enumerate(rows):
        tr=deepcopy(head if idx==0 else body)
        cells=tr.findall(Q('tc'))
        while len(cells)>len(vals):tr.remove(cells.pop())
        for c,v in zip(cells,vals):
            p=c.find(Q('p'))
            if p is None:p=etree.SubElement(c,Q('p'))
            set_text(p,v)
        tbl.append(tr)
    grid=tbl.find(Q('tblGrid'))
    if grid is not None:
        while len(grid)>len(rows[0]):grid.remove(grid[-1])

def drawing(rid,path,docid):
    im=Image.open(path);width=6.35*914400;height=int(width*im.height/im.width)
    p=etree.Element(Q('p'))
    ppr=etree.SubElement(p,Q('pPr'));jc=etree.SubElement(ppr,Q('jc'));jc.set(Q('val'),'center')
    run=etree.SubElement(p,Q('r'));d=etree.SubElement(run,Q('drawing'))
    inline=etree.SubElement(d,'{'+WP+'}inline')
    ext=etree.SubElement(inline,'{'+WP+'}extent');ext.set('cx',str(int(width)));ext.set('cy',str(height))
    effect=etree.SubElement(inline,'{'+WP+'}effectExtent');effect.set('l','0');effect.set('t','0');effect.set('r','0');effect.set('b','0')
    dp=etree.SubElement(inline,'{'+WP+'}docPr');dp.set('id',str(docid));dp.set('name',path.name)
    etree.SubElement(inline,'{'+WP+'}cNvGraphicFramePr')
    g=etree.SubElement(inline,'{'+A+'}graphic');gd=etree.SubElement(g,'{'+A+'}graphicData');gd.set('uri',PIC)
    pic=etree.SubElement(gd,'{'+PIC+'}pic')
    nv=etree.SubElement(pic,'{'+PIC+'}nvPicPr');cnv=etree.SubElement(nv,'{'+PIC+'}cNvPr');cnv.set('id','0');cnv.set('name',path.name);etree.SubElement(nv,'{'+PIC+'}cNvPicPr')
    bf=etree.SubElement(pic,'{'+PIC+'}blipFill');blip=etree.SubElement(bf,'{'+A+'}blip');blip.set('{'+R+'}embed',rid)
    st=etree.SubElement(bf,'{'+A+'}stretch');etree.SubElement(st,'{'+A+'}fillRect')
    sp=etree.SubElement(pic,'{'+PIC+'}spPr');xf=etree.SubElement(sp,'{'+A+'}xfrm');off=etree.SubElement(xf,'{'+A+'}off');off.set('x','0');off.set('y','0');ee=etree.SubElement(xf,'{'+A+'}ext');ee.set('cx',str(int(width)));ee.set('cy',str(height));geo=etree.SubElement(sp,'{'+A+'}prstGeom');geo.set('prst','rect');etree.SubElement(geo,'{'+A+'}avLst')
    return p

with ZipFile(SRC) as z:
    data={n:z.read(n) for n in z.namelist()}
root=etree.fromstring(data['word/document.xml']);body=root.find(Q('body'));els=list(body)
rels=etree.fromstring(data['word/_rels/document.xml.rels'])
ct=etree.fromstring(data['[Content_Types].xml'])

# Texto metodológico permanece; condensam-se resultados e referências.
replacements={
21:'As execuções de referência da H1 são comparadas às da H2 na Tabela 1, após a apresentação do look-ahead.',
46:'A Tabela 1 compara as execuções válidas de referência nas instâncias de três e sete períodos. A H2 usou N = 10, K = 1 na primeira e N = 10, K = 2 na segunda; portanto, a comparação não isola o efeito de K.',
47:'Tabela 1 - Resultados construtivos comparados da H1 e H2',
49:'Fonte: experiments/development/heuristic_h1/metrics.csv e experiments/development/heuristic_h2/metrics.csv. Todas as grades são válidas; tempos arredondados a duas casas.',
51:'Nas duas instâncias, a H2 apresentou objetivo menor que a H1, ao custo de mais tempo de construção. A diferença de configuração entre instâncias impede atribuir o ganho somente a K.',
53:'Para calibrar a H2, variaram-se N, K e a seleção das candidatas. A Figura 1 mostra apenas a instância de sete períodos, evitando comparar objetivos absolutos de instâncias diferentes.',
60:'Na seleção por diversidade, N = 20 e K = 2 alcançaram 57,57 em 26,80 s; aumentar K ou N nas configurações equivalentes não melhorou o objetivo. Na seleção por custo, N = 15 e K = 15 alcançaram o menor objetivo registrado, 56,00, em 93,59 s. Os pontos mostram o custo computacional crescente do look-ahead e a ausência de ganho monotônico.',
61:'A configuração H2 de sete períodos com N = 15, K = 15 e seleção por custo foi adotada como uma das entradas da busca local.',
80:'Na H1 de três períodos, Relocate reduziu o objetivo em 21,62%; na H1 de sete períodos, Swap reduziu em 9,20%. A Tabela 2 e a Figura 2 reúnem os resultados representativos.',
81:'As buscas simples sobre a H2 de três períodos (13,50) e de sete períodos (56,00) não encontraram melhoria nas vizinhanças examinadas.',
82:'Esse contraste motivou o diagnóstico das vizinhanças e, depois, a estratégia composta.',
86:'Na H2 de três períodos, a busca Combinada avaliou 913 vizinhos viáveis sem melhoria; na H2 de sete períodos, foram 1.948. As varreduras completas indicam ótimo local apenas para essas vizinhanças.',
88:'Em outra grade H2 de sete períodos, com objetivo inicial 67,03, movimentos simples produziram melhorias. Assim, a resistência depende da grade inicial.',
109:'A comparação da Tabela 2 usa as mesmas quatro soluções construtivas da rodada 20261122_092942_360854. A Figura 2 destaca os três ganhos principais; os casos sem ganho da H2 permanecem como referência metodológica.',
110:'Tabela 2 - Resultados representativos da busca local em H1 e H2',
112:'Fonte: experiments/development/local_search/comparisons/results.csv, rodada 20261122_092942_360854. Política varredura_completa; limites de 40 s, 5 varreduras, 100.000 avaliações e 30.000 sequências distintas para relocate_swap. Ótimo local vale apenas para a vizinhança explorada.',
116:'Na H2 de sete períodos, a estratégia Combinada permaneceu em 56,00, enquanto relocate_swap atingiu 55,75, uma melhoria de 0,45%.',
117:'A busca composta examinou 20.651 grades finais distintas em 22,52 s. Na H1 de sete períodos, o limite de sequências interrompeu a busca; seu resultado não certifica ótimo local composto.',
118:'A sequência mostra que uma grade sem melhoria por movimentos individuais pode melhorar após uma transição viável em duas etapas.',
119:'A busca composta custou mais que a Combinada simples e não a superou nas outras grades avaliadas.',
133:'Com 20.000 avaliações, melhor_parcial aceitou a melhoria já encontrada e chegou a 55,75; varredura_completa reteve 56,00. Com orçamento maior, a política histórica também alcançou 55,75. A Tabela 3 apresenta a comparação.',
134:'Tabela 3 - Efeito da política de aceitação na H2 de sete períodos',
136:'Fonte: experiments/development/local_search/comparisons/results.csv; mesma grade H2, N = 15, K = 15, seleção por custo e relocate_swap. Limites comuns: 40 s, 5 varreduras e 30.000 sequências.',
146:'Priorizar Relocates neutros permitiu à variante ampla alcançar 55,75, mas sem ganho adicional sobre a estratégia original.',
150:'Com 20.000 avaliações, a ordem inicial da variante ampla ficou em 56,00, enquanto relocate_swap chegou a 55,75; após priorizar movimentos neutros, ambas chegaram a 55,75. Com 200.000 avaliações, a original concluiu em 19,96 s e a ampla atingiu o limite em 57,27 s, ainda em 55,75.',
151:'Na execução ampla final, a única sequência aceita passou por Relocate neutro. Os movimentos intermediários melhoradores ou de piora não trouxeram ganho adicional.',
152:'A ampliação foi retirada da implementação principal pelo maior custo observado sem melhoria adicional nesta grade; os testes não permitem generalizar essa conclusão.',
159:'Foram implementados controles de intensidade, iterações externas, semente pseudoaleatória e orçamento global. A ILS permaneceu como experimento histórico, fora da implementação principal.',
167:'Com busca interna Combinada, foram testadas intensidades 2, 4, 6 e 8, semente 7 e limites de 40 s. Nenhuma execução reduziu o objetivo inicial 56,00; os tempos observados ficaram entre 10,06 e 16,33 s.',
171:'Com relocate_swap como busca interna, intensidades 2, 5 e 10 foram testadas com até 120 s, 10 iterações e 300.000 avaliações.',
172:'Todas alcançaram 55,75, sem melhoria global adicional à busca composta isolada.',
176:'Na comparação de maior orçamento, relocate_swap isolada chegou a 55,75 em 26,31 s. A ILS com intensidade 2 obteve o mesmo objetivo em 102,60 s; intensidades 5 e 10 consumiram cerca de 120 s, também sem ganho adicional.',
177:'As perturbações e novas buscas funcionaram, mas não trouxeram vantagem nesta grade e nas configurações avaliadas.',
178:'Por isso, a ILS não foi mantida na implementação principal. Seus registros históricos foram preservados.',
179:'O conjunto limitado de instâncias e sementes não permite concluir inferioridade geral da ILS.',
186:'A vizinhança ampliada e a ILS não produziram ganho adicional nesta avaliação, enquanto a aceitação parcial aproveitou melhorias já encontradas dentro do orçamento.',
}
for idx,s in replacements.items():set_text(els[idx],s)
# Retiradas de tabelas e parágrafos redundantes.
for idx in [22,23,24,50,54,55,56,57,58,59,82,113,114,115,147,148,149,153,168,169,170,173,174,175,188]:
    if els[idx].getparent() is body:body.remove(els[idx])

set_table(els[48],[
['Instância','Método','Seleção','N','K','Objetivo','Tempo (s)'],
['3 períodos','H1','—','—','—','18,50','0,24'],
['3 períodos','H2','diversidade','10','1','13,50','3,99'],
['7 períodos','H1','—','—','—','67,55','0,65'],
['7 períodos','H2','diversidade','10','2','67,03','12,57']])
set_table(els[111],[
['Origem','Estratégia','Inicial','Final','Melhoria','Tempo (s)','Parada'],
['H1 · 3 períodos','relocate','18,50','14,50','21,62%','0,67','ótimo local'],
['H1 · 7 períodos','swap','67,55','61,333333','9,20%','1,42','ótimo local'],
['H2 · 3 períodos','combinada','13,50','13,50','0,00%','0,25','ótimo local'],
['H2 · 7 períodos','combinada','56,00','56,00','0,00%','1,90','ótimo local'],
['H2 · 7 períodos','relocate_swap','56,00','55,75','0,45%','22,52','ótimo local']])
set_table(els[135],[
['Política','Limite aval.','Final','Tempo (s)','Avaliações','Parada','Parcial aceita'],
['varredura_completa','20.000','56,00','5,60','20.000','limite','não'],
['melhor_parcial','20.000','55,75','6,09','20.000','limite','sim'],
['varredura_completa','100.000','55,75','18,52','66.978','ótimo local','não']])

# Figuras em PNG no DOCX; SVGs correspondentes permanecem no repositório.
next_id=100
for idx,name,caption in [
(60,'heuristic_h2_calibration','Figura 1 - Calibração da H2: tempo de construção e função objetivo em sete períodos. Fonte: experiments/development/heuristic_h2/metrics.csv.'),
(117,'heuristic_local_improvement','Figura 2 - Melhorias representativas da busca local. Fonte: experiments/development/local_search/comparisons/results.csv.'),
(120,'heuristic_h2_schedule_part_1','Figura 3a - Grade H2 melhorada, períodos 1 a 4. Contorno vermelho indica encontro em horário alterado. Fonte: horarios.csv da execução relocate_swap de 22/11/2026.'),
(120,'heuristic_h2_schedule_part_2','Figura 3b - Grade H2 melhorada, períodos 5 a 7. Cada bloco representa dois tempos consecutivos de 50 minutos. Fonte: mesmo horarios.csv da Figura 3a.')]:
    path=FIG/(name+'.png');rid='rIdReport'+str(next_id)
    rel=etree.SubElement(rels,'{'+PR+'}Relationship');rel.set('Id',rid);rel.set('Type','http://schemas.openxmlformats.org/officeDocument/2006/relationships/image');rel.set('Target','media/'+path.name)
    data['word/media/'+path.name]=path.read_bytes()
    anchor=els[idx]
    pos=body.index(anchor)+1
    # Para duas partes após o mesmo parágrafo, inserir na ordem esperada.
    if name.endswith('part_2'):
        pos=body.index(anchor)+3
    template=els[110] if name.startswith('heuristic_h2_schedule') else els[110]
    body.insert(pos,para_from(template,caption));body.insert(pos+1,drawing(rid,path,next_id))
    next_id+=1

# Subseção da solução viável antes da seção 6, com a figura já inserida após o parágrafo 120.
anchor=els[120];pos=body.index(anchor)+1
body.insert(pos,para_from(els[95],'5.3. Apresentação de uma solução viável'))
body.insert(pos+1,para_from(els[92],'A Figura 3 apresenta todos os 66 encontros da grade H2 de sete períodos, construída com N = 15, K = 15 e seleção por custo e melhorada por relocate_swap de 56,00 para 55,75. Os contornos vermelhos identificam os três encontros com horário alterado em relação à grade inicial. Dias, horários, disciplinas e turmas provêm dos arquivos horarios.csv das duas execuções. A grade final foi validada como completa e viável pelas restrições implementadas, incluindo alocações permitidas e ausência de sobreposição por período; 55,75 é o melhor valor encontrado nesta comparação, sem alegação de ótimo global.'))

# Discussão prática após a síntese, ainda no escopo heurístico.
anchor=els[187];pos=body.index(anchor)+1
body.insert(pos,para_from(els[95],'9.1. Aplicabilidade ao contexto da UFLA'))
body.insert(pos+1,para_from(els[92],'Grades que reduzam choques entre disciplinas de períodos diferentes podem facilitar o planejamento de estudantes com pendências curriculares. Sua adoção institucional requer incorporar disponibilidade docente, capacidade e tipo de salas e laboratórios, oferta efetiva de turmas e demanda dos estudantes, fatores ainda não representados integralmente nas instâncias avaliadas. A comparação com os horários atualmente adotados pela UFLA está prevista para a próxima etapa do trabalho: ainda não foi possível obter o arquivo institucional necessário para uma comparação consistente.'))

# Tipo PNG já presente no pacote em geral; garantir declaração.
if not any(e.get('Extension')=='png' for e in ct):
    x=etree.SubElement(ct,'{'+CT+'}Default');x.set('Extension','png');x.set('ContentType','image/png')
data['word/document.xml']=etree.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
data['word/_rels/document.xml.rels']=etree.tostring(rels,xml_declaration=True,encoding='UTF-8',standalone=True)
data['[Content_Types].xml']=etree.tostring(ct,xml_declaration=True,encoding='UTF-8',standalone=True)
with ZipFile(DST,'w',ZIP_DEFLATED) as z:
    for n,b in data.items():z.writestr(n,b)
print(DST)
