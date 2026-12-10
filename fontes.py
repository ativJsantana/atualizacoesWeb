"""Fontes de leitura. O aplicativo nao possui metodos de escrita no Google."""
from __future__ import annotations
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from modelo import ABAS, DadosInvalidos


def ler_snapshot(caminho):
    p = Path(caminho).expanduser().resolve()
    if p.stat().st_size > 30 * 1024 * 1024:
        raise DadosInvalidos('O arquivo de consulta excede o limite de 30 MB.')
    return json.loads(p.read_text(encoding='utf-8-sig'))


def link_drive_seguro(url):
    try:
        u = urlparse(str(url))
        return u.scheme=='https' and u.hostname in {'drive.google.com','docs.google.com'} and not u.username and not u.password
    except ValueError:
        return False


def ler_google(planilha_id, credenciais, limite_linhas=50000):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{10,120}',planilha_id):
        raise DadosInvalidos('Configure o ID da planilha de controle.')
    if not 1000 <= int(limite_linhas) <= 200000:
        raise DadosInvalidos('Limite de leitura inválido.')
    from google.oauth2.service_account import Credentials
    from google.auth.transport.requests import AuthorizedSession
    # Somente Google OAuth; evita desviar credenciais para endpoint configurável.
    if credenciais.get('token_uri') != 'https://oauth2.googleapis.com/token':
        raise DadosInvalidos('O endereço de autenticação da conta de serviço é inválido.')
    cred = Credentials.from_service_account_info(dict(credenciais),scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
    raiz = 'https://sheets.googleapis.com/v4/spreadsheets/' + planilha_id
    with AuthorizedSession(cred) as sessao:
        def obter(url,params):
            r = sessao.get(url,params=params,timeout=45)
            if r.status_code in (401,403):
                raise DadosInvalidos('A conta de serviço não tem acesso de leitura à central, ou a API Google Sheets não está habilitada.')
            if r.status_code==429:
                raise DadosInvalidos('O Google limitou temporariamente as consultas. Aguarde um minuto e atualize.')
            if r.status_code != 200:
                raise DadosInvalidos(f'Não foi possível consultar a central no Google (HTTP {r.status_code}).')
            return r.json()
        meta=obter(raiz,{'fields':'sheets(properties(title,gridProperties(rowCount,columnCount)))'})
        grades={s['properties']['title']:s['properties']['gridProperties'] for s in meta.get('sheets',[])}
        for nome,h in ABAS.items():
            if nome not in grades or grades[nome]['columnCount'] < len(h):
                raise DadosInvalidos(f'Aba {nome} ausente ou incompleta na central.')
            if grades[nome]['rowCount'] > limite_linhas:
                raise DadosInvalidos(f'A aba {nome} excede o limite de leitura configurado. Ajuste a capacidade ou arquive o histórico antes de continuar.')
        tabelas={n:[] for n in ABAS}
        def ler_grupo(nomes):
            tarefas=[]
            for nome in nomes:
                fim=grades[nome]['rowCount']
                coluna=chr(64+len(ABAS[nome]))
                for inicio in range(1,fim+1,1000):
                    tarefas.append((nome,inicio,f"'{nome}'!A{inicio}:{coluna}{min(inicio+999,fim)}"))
            for n in range(0,len(tarefas),8):
                lote=tarefas[n:n+8]
                dados=obter(raiz+'/values:batchGet', [('ranges',r) for _,_,r in lote]+[('valueRenderOption','UNFORMATTED_VALUE')])
                valores=dados.get('valueRanges',[])
                if len(valores)!=len(lote):
                    raise DadosInvalidos('Resposta incompleta do Google Sheets.')
                for (nome,inicio,_),retorno in zip(lote,valores):
                    linhas=retorno.get('values',[])
                    if linhas:
                        # Preserva posicoes fisicas usadas no journal do importador.
                        tabelas[nome].extend([[]] * max(0,inicio-1-len(tabelas[nome])))
                        tabelas[nome].extend(linhas)
        # Congela primeiro o conjunto de lotes concluidos. Novas importacoes ficam
        # para a proxima consulta, mesmo que terminem enquanto lemos os detalhes.
        ler_grupo(['Importacoes'])
        ler_grupo([n for n in ABAS if n!='Importacoes'])
    return {'formato':'ssw.central.snapshot/1','consultado_em':datetime.now(timezone.utc).isoformat(),'abas':tabelas}
