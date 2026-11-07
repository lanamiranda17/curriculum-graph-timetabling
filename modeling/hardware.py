"""Descrição genérica do processador para metadados de experimentos (metrics.csv)."""

import os
from pathlib import Path
import platform
import subprocess
import sys


def _sysctl(chave):
    try:
        resultado = subprocess.run(['sysctl', '-n', chave], capture_output=True,
                                   text=True, timeout=2, check=True)
        return resultado.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def _cpuinfo():
    try:
        return Path('/proc/cpuinfo').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def _modelo_processador(cpuinfo):
    for bloco in cpuinfo.split('\n\n'):
        for linha in bloco.splitlines():
            if ':' in linha:
                chave, valor = linha.split(':', 1)
                if chave.strip().lower() in ('model name', 'hardware') and valor.strip():
                    return valor.strip()
    if sys.platform == 'darwin':
        nome = _sysctl('machdep.cpu.brand_string')
        if nome:
            return nome
    nome = platform.processor().strip()
    if not nome or nome.lower() in ('x86_64', 'amd64', 'aarch64', 'arm64'):
        nome = os.environ.get('PROCESSOR_IDENTIFIER', '').strip()
    return nome or 'não identificado'


def _nucleos_fisicos(cpuinfo):
    # Em uma VM/WSL, a topologia exposta ao sistema pode não ser a do
    # processador físico. Nesse caso, não afirmamos um número de núcleos.
    if any('hypervisor' in linha.split(':', 1)[-1].split()
           for linha in cpuinfo.splitlines() if linha.startswith('flags')):
        return None
    try:
        import psutil
        quantidade = psutil.cpu_count(logical=False)
        if quantidade and quantidade > 0:
            return quantidade
    except ImportError:
        pass
    if sys.platform == 'darwin':
        quantidade = _sysctl('hw.physicalcpu')
        return int(quantidade) if quantidade.isdigit() and int(quantidade) > 0 else None
    nucleos = set()
    for bloco in cpuinfo.split('\n\n'):
        campos = dict((chave.strip().lower(), valor.strip())
                      for linha in bloco.splitlines() if ':' in linha
                      for chave, valor in [linha.split(':', 1)])
        if 'physical id' in campos and 'core id' in campos:
            nucleos.add((campos['physical id'], campos['core id']))
    return len(nucleos) or None


def identificar_hardware():
    """Retorna modelo, núcleos físicos e lógicos; não infere dados ausentes."""
    cpuinfo = _cpuinfo()
    modelo = ' '.join(_modelo_processador(cpuinfo).split()) or 'não identificado'
    fisicos = _nucleos_fisicos(cpuinfo)
    logicos = os.cpu_count()
    fisicos = fisicos if fisicos is not None else 'não identificado'
    logicos = logicos if isinstance(logicos, int) and logicos > 0 else 'não identificado'
    return f'{modelo} ({fisicos} núcleos físicos, {logicos} threads)'
