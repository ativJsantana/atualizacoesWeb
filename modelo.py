"""Leitura e projecao da central. Nenhuma funcao grava nas bases."""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo('America/Sao_Paulo')
ABAS = {
    'CadastroBases': ['base_id','nome','origem','finalidade','publicacao','ativo'],
    'Execucoes': ['execucao_id','processado_em','status_processamento','versao_processador','situacao473','incluidos473','removidos473','cadastros_alterados473','campos_alterados473','exigencias_desmarcadas473','sha256_fonte473'],
    'BasesPorExecucao': ['execucao_id','base_id','processado_em','status_processamento','registros','incluidos','alterados','removidos','pendencias','publicacao'],
    'Alteracoes473': ['evento_id','execucao_id','detectado_em','tipo','documento','nome','campo','anterior','novo','prioridade','motivo','estado_inicial'],
    'Revisoes473': ['revisao_id','evento_id','estado','autor','registrado_em','comentario'],
    'Publicacoes102': ['publicacao_id','execucao_id','base_id','publicado_em','autor','comentario'],
    'Arquivos': ['execucao_id','nome','bytes','sha256','armazenamento','url_drive'],
    'Importacoes': ['execucao_id','sha256_pacote','estado','iniciada_em','concluida_em','reservas_json'],
}
BASES = ['102_COMPLEMENTARES', '102_PAGOS', '473']
NOMES = {'102_COMPLEMENTARES':'102 · Serviços Complementares', '102_PAGOS':'102 · Serviços Pagos', '473':'473 · Cadastro e exigências'}
ESTADOS_REVISAO = {'PENDENTE','EM_ANALISE','CONCLUIDO','DESCARTADO'}
LABEL_ESTADO = {'PENDENTE':'Pendente','EM_ANALISE':'Em análise','CONCLUIDO':'Análise concluída','DESCARTADO':'Descartado'}


class DadosInvalidos(ValueError):
    pass


def instante(valor):
    try:
        d = datetime.fromisoformat(str(valor).replace('Z','+00:00'))
    except ValueError as exc:
        raise DadosInvalidos('Data inválida na central.') from exc
    if d.tzinfo is None:
        raise DadosInvalidos('Uma data da central está sem fuso horário.')
    return d


def data_br(valor):
    return instante(valor).astimezone(FUSO).strftime('%d/%m/%Y às %H:%M') if valor else 'Não informado'


def numero(valor):
    if isinstance(valor, bool):
        raise DadosInvalidos('Contagem inválida na central.')
    if isinstance(valor, float) and not valor.is_integer():
        raise DadosInvalidos('Contagem fracionária na central.')
    try:
        n = int(valor)
    except (ValueError, TypeError) as exc:
        raise DadosInvalidos('Contagem ausente ou inválida na central.') from exc
    if n < 0:
        raise DadosInvalidos('Contagem negativa na central.')
    return n


def registros(nome, valores):
    if not isinstance(valores,list) or not valores or valores[0] != ABAS[nome]:
        raise DadosInvalidos(f'Cabeçalho incompatível na aba {nome}.')
    resultado = []
    for linha, valores_linha in enumerate(valores[1:], 2):
        if not any(v != '' and v is not None for v in valores_linha):
            continue
        if len(valores_linha) > len(ABAS[nome]):
            raise DadosInvalidos(f'Colunas extras na aba {nome}.')
        valores_linha = list(valores_linha) + [''] * (len(ABAS[nome]) - len(valores_linha))
        resultado.append({**dict(zip(ABAS[nome],valores_linha)), '_linha':linha})
    return resultado


@dataclass
class Central:
    tabelas: dict
    execucoes: list
    bases: list
    eventos: list
    arquivos: list
    importacoes: list
    avisos: list
    consultado_em: str

    def ultimas_bases(self):
        resultado = []
        for base_id in BASES:
            candidatas = [b for b in self.bases if b['base_id']==base_id]
            if candidatas:
                resultado.append(max(candidatas,key=lambda b:(instante(b['processado_em']),b['execucao_id'])))
        return resultado

    def pendentes(self):
        return [a for a in self.eventos if a['estado'] in {'PENDENTE','EM_ANALISE'}]


def carregar_central(snapshot):
    if snapshot.get('formato') != 'ssw.central.snapshot/1':
        raise DadosInvalidos('Formato de consulta desconhecido.')
    fonte = snapshot.get('abas',{})
    t = {nome:registros(nome,fonte.get(nome)) for nome in ABAS}
    avisos, validos = [], set()
    lotes = {}
    for lote in t['Importacoes']:
        chave = lote['execucao_id']
        if chave in lotes:
            raise DadosInvalidos('ID duplicado no registro de importações.')
        lotes[chave] = lote
        if lote['estado'] not in {'RECEBENDO','CONCLUIDO'}:
            raise DadosInvalidos('Estado de importação desconhecido.')
        if lote['estado'] != 'CONCLUIDO':
            continue
        try:
            reservas = json.loads(lote['reservas_json'])
            instante(lote['concluida_em'])
            for nome in ['Execucoes','BasesPorExecucao','Alteracoes473','Arquivos']:
                r = reservas[nome]
                inicio, quantidade = numero(r['inicio']),numero(r['quantidade'])
                linhas = [d for d in t[nome] if d['execucao_id']==chave]
                if inicio < 2 or len(linhas) != quantidade or any(
                    not inicio <= d['_linha'] < inicio + quantidade for d in linhas
                ):
                    raise DadosInvalidos('Quantidade ou posição divergente.')
            execucoes = [e for e in t['Execucoes'] if e['execucao_id']==chave]
            bases = [b for b in t['BasesPorExecucao'] if b['execucao_id']==chave]
            if len(execucoes) != 1 or len(bases) != 3 or {b['base_id'] for b in bases} != set(BASES):
                raise DadosInvalidos('Resumo incompleto.')
            e = execucoes[0]
            instante(e['processado_em'])
            if e['status_processamento'] not in {'CONCLUIDO','CONCLUIDO_COM_PENDENCIAS'}:
                raise DadosInvalidos('Processamento não concluído.')
            eventos = [a for a in t['Alteracoes473'] if a['execucao_id']==chave]
            tipos = Counter(a['tipo'] for a in eventos)
            alterados = {a['documento'] for a in eventos if a['tipo']=='ALTERACAO'}
            desmarcadas = sum(a['tipo']=='ALTERACAO' and a['campo'] in {'AGEND','ENTDIF','PALET','SEPAR','CAPAT','DEDIC'} and a['anterior']=='X' and a['novo']=='' for a in eventos)
            for campo, valor in [('incluidos473',tipos['INCLUSAO']),('removidos473',tipos['REMOCAO']),('campos_alterados473',tipos['ALTERACAO']),('cadastros_alterados473',len(alterados)),('exigencias_desmarcadas473',desmarcadas)]:
                if numero(e[campo]) != valor:
                    raise DadosInvalidos('Diferenças e resumo não conferem.')
            if e['situacao473'] not in {'COMPARADO','REFERENCIA_INICIAL'} or (e['situacao473']=='REFERENCIA_INICIAL' and eventos):
                raise DadosInvalidos('Referência inicial inconsistente.')
            for b in bases:
                if b['processado_em'] != e['processado_em'] or b['status_processamento'] != e['status_processamento']:
                    raise DadosInvalidos('Data ou estado divergente entre base e execução.')
                for col in ['registros','incluidos','alterados','removidos','pendencias']:
                    b[col] = numero(b[col])
            validos.add(chave)
        except (KeyError,ValueError,TypeError) as exc:
            raise DadosInvalidos('Os registros de uma execução concluída não conferem. Atualize a consulta e confira a central antes de usar os indicadores.') from exc
    execucoes = [e for e in t['Execucoes'] if e['execucao_id'] in validos]
    bases = [b for b in t['BasesPorExecucao'] if b['execucao_id'] in validos]
    eventos = [a.copy() for a in t['Alteracoes473'] if a['execucao_id'] in validos]
    if len({a['evento_id'] for a in eventos}) != len(eventos):
        raise DadosInvalidos('Há diferenças com identificadores duplicados.')
    for a in eventos:
        doc = a['documento']
        if not isinstance(doc,str) or len(doc)!=14 or not doc.isascii() or not doc.isdigit():
            raise DadosInvalidos('Um documento da 473 perdeu o formato de texto com 14 posições.')
        if a['tipo'] not in {'INCLUSAO','REMOCAO','ALTERACAO'} or a['prioridade'] not in {'ALTA','NORMAL'}:
            raise DadosInvalidos('Tipo ou prioridade de diferença inválido.')
        desmarcada = a['tipo']=='ALTERACAO' and a['campo'] in {'AGEND','ENTDIF','PALET','SEPAR','CAPAT','DEDIC'} and a['anterior']=='X' and a['novo']==''
        if a['prioridade'] != ('ALTA' if a['tipo']=='REMOCAO' or desmarcada else 'NORMAL'):
            raise DadosInvalidos('A prioridade de uma diferença foi alterada de forma inconsistente.')
        instante(a['detectado_em'])
        a.update(estado='PENDENTE',autor='',revisado_em='',comentario='')
    por_evento = {a['evento_id']:a for a in eventos}
    revisoes, ids_revisao = {}, set()
    for r in t['Revisoes473']:
        if r['revisao_id'] in ids_revisao:
            raise DadosInvalidos('ID de revisão duplicado.')
        ids_revisao.add(r['revisao_id'])
        if r['evento_id'] not in por_evento:
            continue
        if r['estado'] not in ESTADOS_REVISAO or not r['autor']:
            raise DadosInvalidos('Uma análise possui estado ou responsável inválido.')
        quando = instante(r['registrado_em'])
        anterior = revisoes.get(r['evento_id'])
        if anterior is None or (quando,r['revisao_id']) > (instante(anterior['registrado_em']),anterior['revisao_id']):
            revisoes[r['evento_id']] = r
    for chave,r in revisoes.items():
        por_evento[chave].update(estado=r['estado'],autor=r['autor'],revisado_em=r['registrado_em'],comentario=r['comentario'])
    for b in bases:
        if b['base_id']=='473':
            b['publicacao_exibida'] = 'Histórico e alertas'
        else:
            publicacoes = [p for p in t['Publicacoes102'] if p['execucao_id']==b['execucao_id'] and p['base_id']==b['base_id']]
            for p in publicacoes:
                instante(p['publicado_em'])
                if not p['autor']:
                    raise DadosInvalidos('Publicação sem responsável.')
            b['publicacao_exibida'] = 'Publicação registrada' if publicacoes else 'Aguardando envio manual'
    return Central(t, sorted(execucoes,key=lambda e:instante(e['processado_em']),reverse=True), bases,
        sorted(eventos,key=lambda a:instante(a['detectado_em']),reverse=True),
        [a for a in t['Arquivos'] if a['execucao_id'] in validos],t['Importacoes'],list(dict.fromkeys(avisos)),snapshot.get('consultado_em',''))
