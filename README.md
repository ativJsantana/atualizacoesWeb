# Central de Bases SSW

Painel Streamlit para acompanhar as duas bases 102 e o histórico da 473. Primeira versão de consulta, preparada para Python 3.12.

## Funcionalidades

- Último processamento por base, inclusões, alterações e pendências.
- Histórico de execuções e situação das publicações manuais.
- Diferenças da 473 com documento, campo, valor anterior, novo valor e análise registrada.
- Pendências antigas preservadas quando uma execução nova vem sem mudanças.
- Prioridade alta para remoções e exigências desmarcadas ainda em aberto.
- Arquivos por execução. Um arquivo LOCAL sem URL não ganha botão de download.
- Consulta automática a cada minuto enquanto a página estiver aberta.

O Python de processamento continua separado. O Apps Script recebe os pacotes no Drive e grava na central. Este painel lê a central sem modificar planilhas, SharePoint, relatórios ou referências históricas.

## Testar a demonstração

O modo inicial usa somente os dados fictícios de `exemplos/dados_demo.json`. Nenhuma credencial é necessária nesse modo.

No PowerShell, dentro da pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Abra o endereço local informado pelo Streamlit. Esses comandos dispensam a ativação do ambiente no PowerShell.

## Publicar a demonstração

1. Coloque os arquivos no repositório `ativJsantana/atualizacoesWeb`.
2. Acesse https://share.streamlit.io/ e conecte o GitHub.
3. Em **Create app**, escolha o repositório, a branch com o código e `app.py` como arquivo principal.
4. Em **Advanced settings**, selecione Python 3.12.
5. Publique e confira as quatro telas. Sem Secrets, o site continua mostrando somente dados fictícios.

O repositório foi encontrado como público. Dados reais, cópias da central e credenciais ficam fora do código publicado. O `.gitignore` exclui Secrets, chaves, ambientes virtuais e a pasta `local/`.

## Conectar os dados reais

São duas configurações separadas: identificar o visitante e permitir que o servidor leia a planilha.

### Leitura da planilha

1. Em um projeto Google Cloud da empresa, habilite a **Google Sheets API**.
2. Crie uma conta de serviço de leitura e a credencial apropriada. O exemplo fornecido utiliza uma chave JSON mantida somente nos Secrets do aplicativo.
3. Compartilhe somente a planilha de controle com o e-mail da conta de serviço, como **Leitor**. O painel não precisa de permissão de escrita nem das pastas de relatórios do SSW.
4. Preencha `[app]` e `[gcp_service_account]` conforme `.streamlit/secrets.example.toml`.

O ID da planilha é o trecho entre `/d/` e `/edit` no endereço da Central de acompanhamento SSW. Não é necessário publicar a planilha na web.

### Login Google

1. No Google Auth Platform, configure um cliente OAuth do tipo **Web application**, com o público apropriado à organização.
2. Cadastre `http://localhost:8501/oauth2callback` para testes e o callback do endereço real publicado, terminado em `/oauth2callback`.
3. Preencha `[auth]` e gere um `cookie_secret` forte localmente: `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
4. Em `[access]`, cadastre os e-mails explicitamente autorizados.
5. Configure `source = "google"` em `[app]`.

Na sua máquina, use `.streamlit/secrets.toml`. Na hospedagem, use **App settings > Secrets**. Não envie chaves ou client secrets pelo chat e não faça commit desse arquivo.

Dados reais exigem login Google, e-mail verificado, identidade ainda válida e presença na lista de acesso. A leitura começa depois dessas verificações, que se repetem a cada atualização. A identificação do visitante não concede acesso à planilha: o servidor utiliza a conta de serviço separada.

Se a criação do projeto, conta de serviço, chave ou cliente OAuth estiver bloqueada, use um projeto e um método de autenticação liberados pela TI. A demonstração continua disponível enquanto a conexão real não estiver configurada.

## Regras dos indicadores

- `Importacoes` é lida primeiro; apenas lotes CONCLUIDO entram nos indicadores.
- As contagens e os intervalos reservados por execução são conferidos. Um lote concluído com detalhes incompletos bloqueia os indicadores, em vez de reduzir silenciosamente a quantidade de alertas.
- Cada base mostra sua execução concluída mais recente, considerando o fuso do processamento.
- A referência inicial da 473 é identificada como tal. Zero diferenças nesse caso não representa uma comparação com versão anterior.
- A análise mais recente de cada diferença vem de `Revisoes473`. Sem análise, permanece PENDENTE.
- PENDENTE e EM_ANALISE contam como em aberto. CONCLUIDO significa análise concluída, sem afirmar que houve correção no SSW.
- Uma execução sem mudanças não encerra diferenças antigas.
- `Publicacoes102` registra publicações informadas por responsáveis. Gerar um arquivo ou importar um pacote não confirma publicação no SharePoint.
- Os horários aparecem em America/Sao_Paulo. São horários do processamento e da consulta, não da atualização do RPA.
- O período da 455 e a atualização dos arquivos de origem ainda não são campos da central atual. O painel informa essa limitação.

Não reordene fisicamente as linhas gravadas: o journal utiliza intervalos reservados. Use as buscas e os filtros do painel.

## Escopo e limites

Esta versão permite consulta. O formulário de análise e a confirmação de publicação pelo site serão implementados com gravação centralizada e identidade do usuário. Não há botões que aparentam aprovar mudanças sem registrar a decisão.

Continuam fora desta etapa: agendamento do processamento, transferência automática dos pacotes para o Drive, notificações externas, coleta dos relatórios do SSW e migração para a VPS.

Os relatórios detalhados das 102 estão registrados como arquivos locais. O painel não reconstrói alterações de cada campo a partir de totais. Para apresentar esses detalhes, será preciso disponibilizar os relatórios por execução.

A leitura usa páginas de até 1.000 linhas e permite, por padrão, 50.000 linhas de grade por aba. Um limite excedido exige arquivamento ou ajuste consciente; não há truncamento silencioso. O cache dura até 60 segundos. Importações em andamento entram na consulta seguinte depois de concluídas.

### Prévia local de dados reais

Somente para desenvolvimento, uma cópia no formato `ssw.central.snapshot/1` pode ficar em `local/central_snapshot.json`, fora do Git:

```powershell
$env:SSW_DATA_SOURCE = 'snapshot'
$env:SSW_LOCAL_PREVIEW = '1'
$env:SSW_SNAPSHOT_PATH = (Join-Path $PWD 'local\central_snapshot.json')
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Essa exceção funciona apenas em loopback e não é um modo de publicação. A cópia não se atualiza a partir do Google. Retire as variáveis de prévia ao terminar o teste e nunca envie a cópia real ao repositório.

## Testes

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Os testes cobrem persistência de pendências, lotes incompletos, integridade dos dados, análise/reabertura, publicação separada, documentos, prioridade, fuso, autorização, leitura paginada e as quatro telas.

O login OAuth e a leitura por conta de serviço precisam de validação no ambiente real depois de configurar as credenciais. Os testes simulados não substituem essa validação.

## Referências

- https://docs.streamlit.io/develop/tutorials/databases/private-gsheet
- https://docs.streamlit.io/develop/api-reference/user/st.login
- https://docs.streamlit.io/develop/tutorials/authentication/google
- https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets.values/batchGet
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
