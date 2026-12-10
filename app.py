"""Painel de consulta da Central SSW. Iniciar: streamlit run app.py."""
from __future__ import annotations

import logging
import os
from pathlib import Path
import pandas as pd
import streamlit as st
from acesso import previa_local_permitida, usuario_autorizado
from fontes import ler_google, ler_snapshot, link_drive_seguro
from modelo import BASES, NOMES, LABEL_ESTADO, DadosInvalidos, carregar_central, data_br, instante

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title='Central de Bases SSW',page_icon='📋',layout='wide')
st.markdown('''<style>
    .block-container {padding-top:2rem; padding-bottom:3rem; max-width:1600px}
    h1 {font-size:2.1rem!important;letter-spacing:-.04em}
    h2 {font-size:1.35rem!important;letter-spacing:-.02em}
    h3 {font-size:1.05rem!important}
    .eyebrow {color:#4a687b;font-size:.8rem;letter-spacing:.14em;font-weight:700}
    [data-testid="stMetricValue"] {font-size:1.9rem}
    [data-testid="stVerticalBlockBorderWrapper"] {border-radius:14px}
    [data-testid="stSidebar"] h1 {font-size:1.4rem!important}
    [data-testid="stSidebar"] .stCaption {color:#c0d0dd}
</style>''',unsafe_allow_html=True)


def segredos():
    try:
        return st.secrets.to_dict()
    except FileNotFoundError:
        return {}


SECRETS = segredos()
CONFIG = SECRETS.get('app',{})
FONTE = os.getenv('SSW_DATA_SOURCE',str(CONFIG.get('source','demo')))
PREVIA = previa_local_permitida(FONTE,os.getenv('SSW_LOCAL_PREVIEW',''),st.get_option('server.address'))


def exigir_acesso():
    if FONTE=='demo' or PREVIA:
        return
    auth = SECRETS.get('auth',{})
    permitidos = SECRETS.get('access',{}).get('allowed_emails',[])
    if (not isinstance(permitidos,list) or not permitidos or
        auth.get('server_metadata_url') != 'https://accounts.google.com/.well-known/openid-configuration' or
        len(str(auth.get('cookie_secret',''))) < 32 or
        str(auth.get('cookie_secret','')).startswith('SUBSTITUIR') or
        not auth.get('client_id') or not auth.get('client_secret')):
        st.title('Central de Bases SSW')
        st.info('O acesso aos dados reais ainda não foi configurado. O responsável precisa cadastrar o login Google e a lista de usuários autorizados.')
        st.stop()
    if not st.user.is_logged_in:
        st.title('Central de Bases SSW')
        st.write('Entre com sua conta Google autorizada para acompanhar as bases.')
        st.button('Entrar com Google',type='primary',on_click=st.login)
        st.stop()
    claims = {k:st.user[k] for k in ['email','email_verified','iss','exp'] if k in st.user}
    if not usuario_autorizado(claims,permitidos):
        st.error('Esta conta não está autorizada ou a identificação expirou. Entre novamente ou fale com o administrador.')
        st.button('Sair',on_click=st.logout)
        st.stop()


@st.cache_data(ttl=60,show_spinner=False)
def consultar_google(planilha_id, conta, limite, _credenciais):
    return ler_google(planilha_id,_credenciais,limite)


def dados():
    if FONTE=='demo':
        return carregar_central(ler_snapshot(ROOT/'exemplos'/'dados_demo.json'))
    if FONTE=='snapshot':
        if not PREVIA:
            st.error('A prévia com arquivo local precisa rodar em 127.0.0.1 e ser habilitada explicitamente. Para publicar dados reais, use a conexão Google com login.')
            st.stop()
        caminho = os.getenv('SSW_SNAPSHOT_PATH','')
        if not caminho:
            raise DadosInvalidos('Informe o arquivo de consulta da prévia local.')
        return carregar_central(ler_snapshot(caminho))
    if FONTE=='google':
        cred = SECRETS.get('gcp_service_account',{})
        if not cred:
            raise DadosInvalidos('A conta de serviço de leitura do Google Sheets ainda não foi configurada.')
        snapshot=consultar_google(str(CONFIG.get('spreadsheet_id','')),str(cred.get('client_email','')),int(CONFIG.get('max_rows_per_sheet',50000)),cred)
        return carregar_central(snapshot)
    raise DadosInvalidos('Fonte de dados desconhecida. Configure demo ou google.')


def contagem(n):
    return f'{int(n):,}'.replace(',','.')


def situacao473(e):
    return 'Referência inicial' if e['situacao473']=='REFERENCIA_INICIAL' else 'Comparação realizada'


def quadro_execucoes(central, apenas_id=None):
    linhas=[]
    for e in central.execucoes:
        if apenas_id and e['execucao_id'] != apenas_id:
            continue
        linhas.append({'Processamento':data_br(e['processado_em']),
            'Resultado':'Concluído com pendências' if e['status_processamento']=='CONCLUIDO_COM_PENDENCIAS' else 'Concluído',
            '473':situacao473(e),'Incluídos na 473':int(e['incluidos473']),
            'Removidos da 473':int(e['removidos473']),'Campos alterados':int(e['campos_alterados473']),
            'Exigências desmarcadas':int(e['exigencias_desmarcadas473'])})
    return pd.DataFrame(linhas)


def visao_geral(central):
    st.markdown('<div class="eyebrow">CENTRAL DE BASES</div>',unsafe_allow_html=True)
    st.title('Acompanhamento das atualizações')
    st.write('Processamentos, pendências e histórico de mudanças em um só lugar.')
    pendentes=central.pendentes()
    alta=sum(a['prioridade']=='ALTA' for a in pendentes)
    ultimas=central.ultimas_bases()
    pendencias102=sum(b['pendencias'] for b in ultimas if b['base_id']!='473')
    for coluna,titulo,valor,ajuda in zip(st.columns(4),
        ['Execuções registradas','Diferenças em aberto','Prioridade alta','Pendências das 102'],
        [len(central.execucoes),len(pendentes),alta,pendencias102],
        ['Importações concluídas e conferidas.','Diferenças da 473 sem análise concluída.','Remoções ou exigências desmarcadas ainda em aberto.','Pendências de consulta na última execução de cada 102.']):
        coluna.metric(titulo,contagem(valor),help=ajuda)
    st.space('small')
    st.subheader('Último processamento de cada base')
    if not ultimas:
        st.info('Ainda não há execuções concluídas para apresentar.')
        return
    por_base={b['base_id']:b for b in ultimas}
    por_exec={e['execucao_id']:e for e in central.execucoes}
    for coluna,base_id in zip(st.columns(3),BASES):
        with coluna.container(border=True):
            st.subheader(NOMES[base_id])
            b=por_base.get(base_id)
            if not b:
                st.write('Sem processamento registrado.')
                continue
            st.caption(data_br(b['processado_em']))
            st.metric('Cadastros na versão gerada' if base_id!='473' else 'Cadastros na referência',contagem(b['registros']))
            st.write(f'**{contagem(b["incluidos"])}** incluídos · **{contagem(b["alterados"])}** cadastros alterados')
            if base_id=='473':
                st.info(situacao473(por_exec[b['execucao_id']]))
                st.caption('A 473 é usada para histórico e alertas. Não tem etapa de publicação.')
            else:
                st.write('**'+b['publicacao_exibida']+'**')
                st.caption(f'{contagem(b["pendencias"])} pendências de consulta nesta execução.')
    st.caption('Os horários acima são do processamento em Python. A atualização dos RPAs e o período dos movimentos ainda não são informados nesta central.')
    if alta:
        st.warning(f'{contagem(alta)} diferenças de prioridade alta aguardam análise. Elas permanecem em aberto mesmo quando uma nova execução não traz mudanças.')
    st.subheader('Histórico recente')
    st.dataframe(quadro_execucoes(central).head(8),hide_index=True,width='stretch')


def alteracoes(central):
    st.markdown('<div class="eyebrow">AUDITORIA CADASTRAL</div>',unsafe_allow_html=True)
    st.title('Diferenças da 473')
    st.write('Confira o valor anterior, o novo valor e a situação da análise de cada mudança.')
    c1,c2,c3=st.columns([1,1,2])
    estado=c1.selectbox('Situação',['Em aberto','Todas','Pendente','Em análise','Análise concluída','Descartado'],key='estado_alertas')
    prioridade=c2.selectbox('Prioridade',['Todas','Alta','Normal'],key='prioridade_alertas')
    busca=c3.text_input('Buscar documento, cliente ou campo',key='busca_alertas')
    filtrados=[]
    q=busca.strip().casefold()
    if q and all(c in '0123456789./- ' for c in q):
        q=''.join(c for c in q if c.isdigit())
    for a in central.eventos:
        if estado=='Em aberto' and a['estado'] not in {'PENDENTE','EM_ANALISE'}:
            continue
        if estado not in {'Em aberto','Todas'} and LABEL_ESTADO[a['estado']] != estado:
            continue
        if prioridade!='Todas' and a['prioridade'] != prioridade.upper():
            continue
        if q and q not in ' '.join(str(a[k]) for k in ['documento','nome','campo']).casefold():
            continue
        filtrados.append(a)
    st.caption(f'{contagem(len(filtrados))} diferenças encontradas. Cada linha representa uma mudança, não necessariamente um cliente diferente.')
    if not filtrados:
        st.info('Nenhuma diferença corresponde aos filtros selecionados.')
        return
    linhas=[{'Detectada em':data_br(a['detectado_em']),'Documento':a['documento'],'Cliente':a['nome'],
        'Tipo':{'INCLUSAO':'Inclusão','REMOCAO':'Remoção','ALTERACAO':'Alteração'}[a['tipo']],
        'Campo':a['campo'],'Anterior':a['anterior'] or '(vazio)','Novo':a['novo'] or '(vazio)',
        'Prioridade':a['prioridade'].capitalize(),'Análise':LABEL_ESTADO[a['estado']]} for a in filtrados]
    st.dataframe(pd.DataFrame(linhas),hide_index=True,width='stretch',height=460)
    with st.expander('Consultar detalhes de uma diferença'):
        por_id={a['evento_id']:a for a in filtrados[:200]}
        escolha=st.selectbox('Diferença',list(por_id),format_func=lambda k:f'{por_id[k]["documento"]} · {por_id[k]["campo"]} · {data_br(por_id[k]["detectado_em"])}',key='detalhe_alerta')
        a=por_id[escolha]
        st.write('**Motivo:**',a['motivo'])
        st.write('**Análise:**',LABEL_ESTADO[a['estado']])
        if a['autor']:
            st.write('**Responsável:**',a['autor'])
            st.write('**Registrada em:**',data_br(a['revisado_em']))
            st.write('**Comentário:**',a['comentario'] or 'Sem comentário')
        else:
            st.caption('Ainda não há análise registrada para esta diferença.')
        if len(filtrados)>200:
            st.caption('Os detalhes incluem os primeiros 200 resultados. Use a busca para localizar outra diferença.')
    st.caption('Esta versão permite consulta. O registro de análises pelo painel será adicionado em uma próxima etapa.')


def historico(central):
    st.markdown('<div class="eyebrow">RASTREABILIDADE</div>',unsafe_allow_html=True)
    st.title('Histórico de execuções')
    st.write('Cada execução preserva o resultado gerado naquele processamento.')
    if not central.execucoes:
        st.info('Nenhuma execução concluída foi registrada.')
        return
    st.dataframe(quadro_execucoes(central),hide_index=True,width='stretch')
    por_id={e['execucao_id']:e for e in central.execucoes}
    chave=st.selectbox('Detalhar execução',list(por_id),format_func=lambda k:f'{data_br(por_id[k]["processado_em"])} · {situacao473(por_id[k])}',key='execucao_historico')
    e=por_id[chave]
    if e['situacao473']=='REFERENCIA_INICIAL':
        st.info('Esta execução definiu uma referência inicial para a 473. Zero diferenças não representa uma comparação com uma versão anterior.')
    linhas=[{'Base':NOMES[b['base_id']],'Cadastros':b['registros'],'Incluídos':b['incluidos'],
        'Cadastros alterados':b['alterados'],'Removidos':b['removidos'],'Pendências':b['pendencias'],
        'Publicação':b['publicacao_exibida']} for b in central.bases if b['execucao_id']==chave]
    st.dataframe(pd.DataFrame(linhas),hide_index=True,width='stretch')
    st.caption('As quantidades de execuções diferentes não devem ser somadas como clientes únicos. O período da 455 selecionada pode variar entre processamentos.')


def arquivos(central):
    st.markdown('<div class="eyebrow">RESULTADOS DO PROCESSAMENTO</div>',unsafe_allow_html=True)
    st.title('Arquivos e publicação')
    st.write('Consulte os arquivos registrados e a situação de publicação das duas 102.')
    if not central.execucoes:
        st.info('Ainda não há arquivos de execuções concluídas.')
        return
    por_id={e['execucao_id']:e for e in central.execucoes}
    chave=st.selectbox('Execução',list(por_id),format_func=lambda k:data_br(por_id[k]['processado_em']),key='execucao_arquivos')
    for b in central.bases:
        if b['execucao_id']==chave and b['base_id']!='473':
            st.write('**'+NOMES[b['base_id']]+':** '+b['publicacao_exibida'])
    achados=[a for a in central.arquivos if a['execucao_id']==chave]
    st.dataframe(pd.DataFrame([{'Arquivo':a['nome'],'Tamanho (KB)':round(int(a['bytes'])/1024,1),
        'Disponibilidade':'Link no Google Drive' if link_drive_seguro(a['url_drive']) else 'Registrado como arquivo local'} for a in achados]),hide_index=True,width='stretch')
    for a in achados:
        if link_drive_seguro(a['url_drive']):
            st.link_button('Abrir '+a['nome'],a['url_drive'])
    st.caption('O registro de um arquivo não confirma seu envio ao SharePoint. Os relatórios detalhados das 102 permanecem locais enquanto não houver upload e link registrado.')


exigir_acesso()
with st.sidebar:
    st.title('Central SSW')
    st.caption('Gestão das bases e exigências')
    pagina=st.radio('Navegação',['Visão geral','Diferenças da 473','Histórico','Arquivos e publicação'],label_visibility='collapsed',key='pagina')
    st.divider()
    if st.button('Atualizar consulta',width='stretch'):
        consultar_google.clear()
        st.rerun()
    st.caption('Consulta automática a cada minuto enquanto a página estiver aberta.')
    if FONTE=='demo':
        st.caption('Demonstração com dados fictícios')
    elif PREVIA:
        st.caption('Prévia local com dados reais')
    else:
        st.caption(str(st.user['email']))
        st.button('Sair',on_click=st.logout,width='stretch')


@st.fragment(run_every=60)
def conteudo():
    exigir_acesso()
    if FONTE=='demo':
        st.info('DEMONSTRAÇÃO — dados fictícios. A conexão com a central real será habilitada após configurar o login e o acesso ao Google Sheets.')
    if PREVIA:
        st.warning('PRÉVIA LOCAL — cópia de consulta com dados reais. Os valores não se atualizam a partir do Google neste modo.')
    try:
        central=dados()
    except DadosInvalidos as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        logging.warning('Falha na leitura da central: %s',type(exc).__name__)
        st.error('Não foi possível carregar a central. Verifique a conexão e as credenciais de leitura. Nenhum dado foi alterado.')
        return
    for aviso in central.avisos:
        st.warning(aviso)
    em_curso=sum(l['estado']=='RECEBENDO' for l in central.importacoes)
    if em_curso:
        st.info(f'{em_curso} importação(ões) ainda não concluída(s). Seus resultados ficam fora dos indicadores.')
    {'Visão geral':visao_geral,'Diferenças da 473':alteracoes,'Histórico':historico,'Arquivos e publicação':arquivos}[pagina](central)
    st.divider()
    st.caption('Consulta dos dados: '+data_br(central.consultado_em)+' · Horários de São Paulo · Painel de consulta')


conteudo()
