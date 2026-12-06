"""Avalia F2 e H2 + busca local, com retomada e reaproveitamento da calibração."""

import argparse
import csv
import fcntl
import json
import math
import os
import signal
import subprocess
import sys
from collections import Counter
from datetime import datetime
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from data.load_courses import (
    DIAS, HORAS, EXPERIMENTOS, RAIZ, carregar_disciplinas, componentes_excluidos,
    configuracao_instancia, id_matriz, identificador_instancia, ler_instancia,
    metadados_matriz, periodo_componente, quantidade_encontros, raiz_fase,
)
from experiments.consolidate_results import carregar_fase
from experiments.heuristic_metrics import colunas_do_metodo, ler_consolidado
from experiments.local_search_results import (
    METRIC_COLUMNS, acrescentar_csv, escrever_csv, instancia_curta, ler_csv,
)
from experiments.run_calibration import (
    F2, H2, STATUS_F2, comando_metodo, comando_validacao, conferir_grade,
    configuracoes, ler_validacao, metricas_metodo, opcoes_cli, validacao_aprovada,
)
from experiments.run_local_search_calibration import LIMITES, pasta_execucao
from experiments.validate_fixed_schedule import ler_csv as ler_grade_csv


FASE = 'evaluation'
DESTINO = raiz_fase(FASE)
CALIBRACAO = EXPERIMENTOS / 'calibration'
ANALISE = DESTINO / 'analysis'
BUSCA = 'local_search'
METODOS = {F2: 'f2', H2: 'h2', BUSCA: 'busca_local'}
VALIDACAO = {H2: 'h2', BUSCA: BUSCA}
ERROS = (OSError, ValueError, KeyError, TypeError, RuntimeError)
COLUNAS = (
    'matriz', 'curso', 'base_curricular', 'periodos', 'numero_periodos', 'id_instancia',
    'participou_calibracao', 'disciplinas', 'turmas', 'encontros', 'pares_elegiveis',
    'objetivo_f2', 'limite_inferior_f2', 'gap_f2_percentual', 'status_solver_f2',
    'tempo_construcao_f2_s', 'tempo_resolucao_f2_s', 'tempo_total_f2_s',
    'objetivo_h2', 'objetivo_h2_busca_local', 'tempo_h2_s', 'tempo_busca_local_s',
    'tempo_total_heuristica_s', 'desvio_limite_inferior_percentual',
    'pares_penalizados_f2', 'pares_penalizados_h2', 'pares_penalizados_busca_local',
    *(f'{campo}_{nome}' for nome in METODOS.values()
      for campo in ('status_execucao', 'status_validacao', 'origem', 'id_execucao', 'pasta_resultados', 'erro')),
    'erro_instancia',
)


def preparar_plano(matrizes, dimensoes):
    """Lê as matrizes e resolve 'completo' pelos períodos ainda agendáveis."""
    from modeling.formulation_2.optimization import capacidade_sem_conflitos

    plano = []
    ids = set()
    capacidade = capacidade_sem_conflitos(DIAS, HORAS)
    for dados in matrizes:
        base = {'matriz': dados.name}
        try:
            metadata = metadados_matriz(dados)
            matriz = id_matriz(metadata)
            if matriz in ids:
                raise ValueError(f'Matriz duplicada: {matriz}.')
            ids.add(matriz)
            base.update(matriz=matriz, curso=metadata['curso'], base_curricular=metadata['base_curricular'],
                        participou_calibracao=any(
                            (CALIBRACAO / matriz / metodo / 'metrics.csv').is_file() for metodo in METODOS))
            if not (dados / 'curriculum_relations.csv').is_file():
                raise ValueError(f'Relações curriculares ausentes em {dados}.')
            with (dados / 'courses.csv').open(encoding='utf-8-sig', newline='') as arquivo:
                cursos = list(csv.DictReader(arquivo))
            excluidos = componentes_excluidos(dados, {c['course_code'] for c in cursos})
            completo = tuple(sorted({periodo_componente(c) for c in cursos if c['course_code'] not in excluidos}))
            if not completo:
                raise ValueError('Nenhum período com disciplinas agendáveis.')
        except ERROS as erro:
            for tamanho in dimensoes:
                linha = dict(base, numero_periodos='' if tamanho == 'completo' else tamanho,
                             periodos=tamanho, erro_instancia=str(erro))
                plano.append((linha, dados, None, None))
            continue

        recortes = dict.fromkeys(completo if d == 'completo' else tuple(range(1, d + 1)) for d in dimensoes)
        for periodos in recortes:
            linha = dict(base, numero_periodos=len(periodos), periodos=' '.join(map(str, periodos)))
            try:
                disciplinas = carregar_disciplinas(periodos, dados=dados)
                instancia = configuracao_instancia(disciplinas, DIAS, HORAS, dados=dados, periodos=periodos)
                demanda = Counter()
                disciplinas_por_periodo = Counter(d['periodo'] for d in disciplinas.values())
                for d in disciplinas.values():
                    demanda[d['periodo']] += quantidade_encontros(d)
                pares = sum(a * b for a, b in combinations(disciplinas_por_periodo.values(), 2))
                linha.update(id_instancia=identificador_instancia(instancia), disciplinas=len(disciplinas),
                             turmas=sum(instancia['turmas'].values()), encontros=sum(demanda.values()),
                             pares_elegiveis=pares)
                excessos = [f'{p} ({n} encontros)' for p, n in sorted(demanda.items()) if n > capacidade]
                if excessos:
                    raise ValueError(f'Grade de referência excede {capacidade} posições semanais nos períodos '
                                     + ', '.join(excessos) + '.')
                plano.append((linha, dados, disciplinas, instancia))
            except ERROS as erro:
                linha['erro_instancia'] = str(erro)
                plano.append((linha, dados, None, None))
    return sorted(plano, key=lambda item: (item[0]['numero_periodos'] or math.inf, item[0]['matriz']))


def encerrar(processo):
    """Encerra o grupo do subprocesso, dando tempo para a saída normal."""
    for sinal, espera in ((signal.SIGTERM, 5), (signal.SIGKILL, None)):
        try:
            os.killpg(processo.pid, sinal)
        except ProcessLookupError:
            pass
        try:
            processo.communicate(timeout=espera)
            return
        except subprocess.TimeoutExpired:
            pass


def executar(comando, trava, tempo=None):
    with subprocess.Popen(comando, cwd=RAIZ, start_new_session=True, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          errors='replace', pass_fds=(trava.fileno(),)) as processo:
        try:
            saida, erro = processo.communicate(timeout=tempo)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            encerrar(processo)
            raise
        if processo.returncode:
            detalhe = erro.strip() or '\n'.join(saida.splitlines()[-5:])
            raise ValueError(f'{comando[2]} terminou com código {processo.returncode}. {detalhe}'.strip())


def historico(raiz, metodo):
    if metodo == F2:
        return {raiz / pasta: metrica for pasta, metrica in metricas_metodo(raiz, metodo).items()}
    arquivo = raiz / 'metrics.csv'
    metricas = ler_consolidado(arquivo, 'H2') if metodo == H2 else ler_csv(arquivo, METRIC_COLUMNS)
    return {pasta_execucao(raiz, metrica): metrica for metrica in metricas}


def conferir(pasta, metrica, registro, disciplinas, origem, tempo_h2):
    """Confere a identidade, a conclusão e os artefatos sem resolver novamente."""
    if ler_instancia(pasta) != registro or None in metrica or None in metrica.values():
        raise ValueError('Identidade, parâmetros ou métricas incompatíveis.')
    metodo = registro['metodo']
    instancia = registro['instancia']
    periodos = ' '.join(map(str, instancia['periodos']))
    parametros = registro['parametros']
    viavel = True
    if metodo == F2:
        tempos = ('tempo_construcao_s', 'tempo_resolucao_s')
        if (metrica['solver'] != 'gurobi' or metrica['status'] not in STATUS_F2 or
                metrica['periodos'] != periodos or int(metrica['disciplinas']) != len(disciplinas) or
                metrica['log'] != f'runs/{pasta.name}/gurobi.log' or not (pasta / 'gurobi.log').stat().st_size):
            raise ValueError('Status, métricas ou log da F2 incompatíveis.')
        viavel = metrica['status'] not in ('sem_solucao_viavel', 'inviavel')
        if viavel != bool(metrica['objetivo']):
            raise ValueError('Objetivo incompatível com o status da F2.')
        for campo in ('melhor_limite', 'gap_percentual'):
            if metrica[campo] and not math.isfinite(float(metrica[campo])):
                raise ValueError(f'Métrica inválida da F2: {campo}.')
    elif metodo == H2:
        # No calendário padrão, a seleção por custo preserva a ordem
        # (custo, alternativa) após a otimização da enumeração.
        tempos = ('tempo_segundos',)
        if (metrica['status_validacao'] != 'valida' or metrica['periodos'] != periodos or
                metrica['metodo'] != 'H2 - sem diversidade' or
                int(metrica['disciplinas']) != len(disciplinas) or
                int(metrica['disciplinas_agendadas']) != len(disciplinas) or
                metrica['disciplinas_nao_agendadas'] != '0' or
                (int(metrica['k']), int(metrica['candidatos'])) !=
                (parametros['k'], parametros['candidatos']) or float(metrica['tempo_segundos']) > tempo_h2):
            raise ValueError('Grade, parâmetros ou duração da H2 incompatíveis.')
    else:
        tempos = ('tempo_busca_segundos', 'tempo_total_segundos')
        pasta_h2, h2, _ = origem
        if (metrica['status_validacao'] != 'valida' or metrica['heuristica'] != 'H2' or
                metrica['selecao'] != 'custo' or metrica['instancia'] != instancia_curta(periodos) or
                metrica['id_solucao_inicial'] != pasta_h2.name or
                (metrica['k'], metrica['n']) != (h2['k'], h2['candidatos']) or
                metrica['estrategia'] != parametros['estrategia'] or
                metrica['politica_aceitacao'] != parametros['politica_aceitacao'] or
                float(metrica['limite_tempo_s']) != parametros['tempo'] or
                int(metrica['limite_iteracoes']) != parametros['iteracoes'] or
                int(metrica['limite_avaliacoes']) != parametros['avaliacoes'] or
                not metrica['criterio_parada'] or
                not math.isclose(float(metrica['objetivo_inicial']), float(h2['objetivo']), abs_tol=1e-6) or
                not math.isclose(float(metrica['tempo_total_segundos']),
                                 float(h2['tempo_segundos']) + float(metrica['tempo_busca_segundos']))):
            raise ValueError('Busca local ou origem H2 incompatível.')
    if any(not 0 <= float(metrica[campo]) < math.inf for campo in tempos):
        raise ValueError('Tempo de execução inválido.')
    if viavel:
        grade = dict(metrica, objetivo=metrica.get('objetivo', metrica.get('objetivo_final')))
        conferir_grade(pasta, grade, instancia, disciplinas, dict(dias=DIAS, horas=HORAS), metodo)
    return viavel


def checar_validacao(pasta, metrica, registro):
    metodo = registro['metodo']
    if metodo == F2:
        return None
    arquivo = pasta.parents[2] / 'validation' / VALIDACAO[metodo] / 'resultado.csv'
    relatorio = ler_validacao(arquivo, pasta, registro['id_instancia'])
    if relatorio is not None:
        instancia = registro['instancia']
        dados = dict(metrica, periodos=' '.join(map(str, instancia['periodos'])),
                     disciplinas=str(len(instancia['componentes'])))
        if metodo == BUSCA:
            dados.update(objetivo=metrica['objetivo_final'], candidatos=metrica['n'])
        if relatorio['selecao'] != 'custo' or not validacao_aprovada(relatorio, dados):
            raise ValueError('Validação cruzada reprovada ou incompatível.')
    return relatorio


def buscar_compativel(historicos, registro, disciplinas, origem, tempo_h2):
    pendente = None
    metodo = registro['metodo']
    for fase, metricas in historicos:
        esperado = dict(registro, fase=fase)
        for pasta, metrica in metricas.items():
            try:
                if ler_instancia(pasta) != esperado:
                    continue
                conferir(pasta, metrica, esperado, disciplinas, origem, tempo_h2)
                relatorio = checar_validacao(pasta, metrica, esperado)
            except ERROS:
                continue
            if metodo == F2 or relatorio is not None:
                return (pasta, metrica, relatorio), fase
            if fase == FASE and pendente is None:
                pendente = (pasta, metrica, None), fase
    return pendente or (None, None)


def executar_h2(comando, destino, registro, disciplinas, tempo, trava):
    # Só publica a execução após a CLI terminar com sucesso e os artefatos
    # passarem pela conferência. O timeout nunca deixa uma métrica reutilizável.
    destino.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='.h2-', dir=destino) as temporario:
        raiz = Path(temporario)
        executar([*comando, '--saida', str(raiz)], trava, tempo)
        metricas = historico(raiz, H2)
        if len(metricas) != 1:
            raise ValueError('A H2 deve gerar exatamente um registro de execução.')
        pasta, metrica = next(iter(metricas.items()))
        conferir(pasta, metrica, registro, disciplinas, None, tempo)
        final = destino / 'runs' / pasta.name
        final.parent.mkdir(exist_ok=True)
        pasta.rename(final)
        acrescentar_csv(destino / 'metrics.csv', [metrica], colunas_do_metodo('H2'), ('id_execucao',))
    return final, metrica, None


def obter_resultado(registro, disciplinas, origem, dados, tempo_h2, trava, andamento):
    metodo = registro['metodo']
    matriz = registro['instancia']['matriz']
    destino = DESTINO / matriz / metodo
    anteriores = historico(destino, metodo)
    try:
        calibradas = historico(CALIBRACAO / matriz / metodo, metodo)
    except ERROS as erro:
        andamento['aviso_calibracao'] = str(erro)
        calibradas = {}
    aceito, fase = buscar_compativel(((FASE, anteriores), ('calibration', calibradas)),
                                    registro, disciplinas, origem, tempo_h2)
    comuns = ['--dados', str(dados), '--fase', FASE]
    if aceito is None:
        parametros = registro['parametros']
        if metodo == BUSCA:
            opcoes = {campo: parametros[campo] for campo in (*LIMITES, 'estrategia')}
            comando = [sys.executable, '-m', 'heuristics.local_search', str(origem[0]), *comuns,
                       *opcoes_cli(opcoes)]
        else:
            periodos = '-'.join(map(str, registro['instancia']['periodos']))
            comando = comando_metodo([*comuns, '--periodos', periodos], metodo, parametros)
        if metodo == H2:
            aceito = executar_h2(comando, destino, registro, disciplinas, tempo_h2, trava)
        else:
            executar([*comando, '--saida', str(destino)], trava)
            metricas = historico(destino, metodo)
            novas = metricas.keys() - anteriores.keys()
            if len(novas) != 1:
                raise ValueError(f'Esperava uma nova execução de {metodo}. Obtive {len(novas)}.')
            pasta = novas.pop()
            metrica = metricas[pasta]
            conferir(pasta, metrica, registro, disciplinas, origem, tempo_h2)
            aceito = pasta, metrica, None
        andamento.update(status_execucao='concluida', origem=FASE)
    else:
        andamento.update(status_execucao='reutilizada', origem=fase)

    pasta, metrica, relatorio = aceito
    andamento.update(id_execucao=pasta.name, pasta_resultados=str(pasta))
    if metodo in VALIDACAO and relatorio is None:
        andamento['status_validacao'] = 'pendente'
        try:
            executar(comando_validacao(pasta, comuns), trava)
            relatorio = checar_validacao(pasta, metrica, registro)
            if relatorio is None:
                raise ValueError('Relatório da validação cruzada ausente.')
        except ERROS:
            relatorio = ler_validacao(pasta.parents[2] / 'validation' / VALIDACAO[metodo] / 'resultado.csv',
                                      pasta, registro['id_instancia'])
            andamento['status_validacao'] = (relatorio or {}).get('resultado', 'erro')
            raise
    andamento['status_validacao'] = (relatorio['resultado'] if relatorio else
                                     'valida' if metrica['objetivo'] else 'sem_incumbente')
    return pasta, metrica, relatorio


def consolidar(linha, aceitas):
    """Aplica o consolidador aos registros selecionados, preservando a fase de origem."""
    metricas = {}
    with TemporaryDirectory(prefix='avaliacao-') as temporario:
        for metodo, (pasta, metrica, validacao) in aceitas.items():
            fase = linha[f'origem_{METODOS[metodo]}']
            raiz = Path(temporario) / fase / linha['matriz']
            destino = raiz / metodo
            (destino / 'runs').mkdir(parents=True)
            (destino / 'runs' / pasta.name).symlink_to(pasta, target_is_directory=True)
            escrever_csv(destino / 'metrics.csv', [metrica], tuple(metrica))
            if validacao is not None:
                arquivo = raiz / 'validation' / VALIDACAO[metodo] / 'resultado.csv'
                escrever_csv(arquivo, [validacao], tuple(validacao))
        for fase in (FASE, 'calibration'):
            for metrica in carregar_fase(Path(temporario) / fase, fase):
                if metrica['id_instancia'] != linha['id_instancia']:
                    raise ValueError('Identidade incompatível na consolidação.')
                metricas[metrica['metodo']] = metrica

    for metodo, (pasta, _, _) in aceitas.items():
        if (pasta / 'conflitos.csv').is_file():
            pares = ler_grade_csv(pasta, 'conflitos.csv', ('penalizado_z',))
            linha[f'pares_penalizados_{METODOS[metodo]}'] = sum(int(par['penalizado_z']) for par in pares)
    f2, h2, busca = (metricas.get(metodo, {}) for metodo in METODOS)
    linha.update(objetivo_f2=f2.get('objetivo', ''), limite_inferior_f2=f2.get('limite_inferior', ''),
                 gap_f2_percentual=f2.get('gap_percentual', ''), status_solver_f2=f2.get('status', ''),
                 tempo_construcao_f2_s=f2.get('tempo_construcao_s', ''),
                 tempo_resolucao_f2_s=f2.get('tempo_execucao_s', ''), tempo_total_f2_s=f2.get('tempo_total_s', ''),
                 objetivo_h2=h2.get('objetivo', ''), tempo_h2_s=h2.get('tempo_total_s', ''),
                 objetivo_h2_busca_local=busca.get('objetivo', ''), tempo_busca_local_s=busca.get('tempo_execucao_s', ''),
                 tempo_total_heuristica_s=busca.get('tempo_total_s', ''))
    limite, objetivo = linha['limite_inferior_f2'], linha['objetivo_h2_busca_local']
    if limite != '' and objetivo != '' and float(limite) > 0:
        linha['desvio_limite_inferior_percentual'] = 100 * (float(objetivo) - float(limite)) / float(limite)


def rodar(plano, parametros, tempo_h2, trava, log):
    def registrar(evento):
        log.write(json.dumps(dict(evento, data_hora=datetime.now().astimezone().isoformat()),
                             ensure_ascii=False) + '\n')

    linhas = []
    falhou = False
    for linha, dados, disciplinas, instancia in plano:
        if instancia is None:
            falhou = True
            for nome in METODOS.values():
                linha[f'status_execucao_{nome}'] = 'bloqueada'
                linha[f'status_validacao_{nome}'] = 'nao_executada'
        else:
            aceitas = {}
            for metodo, nome in METODOS.items():
                evento = {c: linha[c] for c in ('matriz', 'periodos', 'id_instancia')}
                andamento = {'status_validacao': 'nao_executada'}
                origem = aceitas.get(H2)
                if metodo == BUSCA and origem is None:
                    andamento.update(status_execucao='bloqueada', erro='Grade H2 aprovada indisponível.')
                else:
                    opcoes = parametros[metodo]
                    if metodo == BUSCA:
                        opcoes = dict(opcoes, heuristica='H2', id_solucao_inicial=origem[0].name,
                                      configuracao_inicial=parametros[H2])
                    registro = dict(instancia=instancia, id_instancia=linha['id_instancia'],
                                    fase=FASE, metodo=metodo, parametros=opcoes)
                    inicio = dict(evento, metodo=metodo, status_execucao='iniciada', parametros=opcoes)
                    if metodo == H2:
                        inicio['limite_externo_s'] = tempo_h2
                    registrar(inicio)
                    try:
                        aceitas[metodo] = obter_resultado(registro, disciplinas, origem, dados,
                                                          tempo_h2, trava, andamento)
                    except subprocess.TimeoutExpired:
                        andamento.update(status_execucao='tempo_limite', status_validacao='nao_executada',
                                         erro=f'H2 interrompida pelo limite externo de {tempo_h2:g} s.')
                    except KeyboardInterrupt:
                        andamento.update(status_execucao='interrompida')
                        registrar(dict(evento, metodo=metodo, **andamento))
                        raise
                    except ERROS as erro:
                        andamento.update(status_execucao='falha', erro=str(erro))
                registrar(dict(evento, metodo=metodo, **andamento))
                linha.update({f'{campo}_{nome}': valor for campo, valor in andamento.items()})
            try:
                consolidar(linha, aceitas)
            except ERROS as erro:
                linha['erro_instancia'] = str(erro)
            falhou |= len(aceitas) != len(METODOS) or bool(linha.get('erro_instancia'))
        linhas.append(linha)
        registrar(linha)
        escrever_csv(ANALISE / 'evaluation_summary.csv', linhas, COLUNAS)
    return int(falhou)


def ler_dimensao(valor):
    if valor == 'completo':
        return valor
    try:
        dimensao = int(valor)
        if dimensao >= 1:
            return dimensao
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('Use um número positivo de períodos ou completo.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dados', nargs='+', required=True, type=Path)
    parser.add_argument('--periodos', nargs='+', type=ler_dimensao, default=(3, 5, 'completo'))
    parser.add_argument('--tempo-exato', type=float, default=300.0)
    parser.add_argument('--tempo-h2', type=float, default=600.0)
    parser.add_argument('--dry-run', action='store_true', help='Confere o plano sem gerar arquivos ou executar métodos')
    args = parser.parse_args()
    if not all(0 < tempo < math.inf for tempo in (args.tempo_exato, args.tempo_h2)):
        parser.error('Os limites de tempo devem ser positivos e finitos.')
    matrizes = dict.fromkeys(pasta.resolve() for pasta in args.dados)
    dimensoes = list(dict.fromkeys(args.periodos))
    try:
        if args.dry_run:
            return int(any(linha.get('erro_instancia') for linha, *_ in preparar_plano(matrizes, dimensoes)))
        ANALISE.mkdir(parents=True, exist_ok=True)
        with (ANALISE / '.evaluation.lock').open('a') as trava:
            fcntl.flock(trava, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with (ANALISE / 'execucoes.jsonl').open('a', encoding='utf-8', buffering=1) as log:
                try:
                    plano = preparar_plano(matrizes, dimensoes)
                    grade = configuracoes(argparse.Namespace(tempo_exato=args.tempo_exato, k=[15], candidatos=[10]))
                    parametros = {metodo: opcoes for metodo, opcoes in grade if metodo in (F2, H2)}
                    parametros[BUSCA] = dict(LIMITES, estrategia='combinada')
                    return rodar(plano, parametros, args.tempo_h2, trava, log)
                except ERROS as erro:
                    log.write(json.dumps(dict(status_execucao='falha', erro=str(erro)), ensure_ascii=False) + '\n')
                    return 1
    except ERROS:
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
