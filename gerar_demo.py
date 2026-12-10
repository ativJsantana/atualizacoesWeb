"""Gera apenas exemplos artificiais para demonstracao e testes."""
import json
from pathlib import Path
from modelo import ABAS


def criar_demo():
    abas={n:[h.copy()] for n,h in ABAS.items()}
    for base,nome in [('102_COMPLEMENTARES','102 - Serviços Complementares'),('102_PAGOS','102 - Serviços Pagos'),('473','473 - Histórico')]:
        abas['CadastroBases'].append([base,nome,'Fonte de demonstração','Exemplo fictício','NAO_SE_APLICA' if base=='473' else 'MANUAL','SIM'])
    for i in range(1,4):
        run='run_'+str(i)*64
        data=f'2026-12-0{i}T08:00:00-03:00'
        mudou=i==2
        eventos=[]
        if mudou:
            for j,tipo,doc,campo,a,b,prioridade,motivo in [
                (1,'ALTERACAO','00000000000001','AGEND','X','','ALTA','Exigência desmarcada: conferir'),
                (2,'ALTERACAO','00000000000001','NOME','CLIENTE ANTIGO','CLIENTE EXEMPLO','NORMAL','Alteração cadastral'),
                (3,'INCLUSAO','00000000000002','CADASTRO','','Presente','NORMAL','Conferir novo cadastro'),
                (4,'REMOCAO','00000000000003','CADASTRO','Presente','','ALTA','Conferir exclusão ou extração incompleta')]:
                eventos.append(['evt_'+str(j)*64,run,data,tipo,doc,'CLIENTE EXEMPLO '+str(j),campo,a,b,prioridade,motivo,'PENDENTE'])
        tabelas={
            'Execucoes':[[run,data,'CONCLUIDO_COM_PENDENCIAS','demo','REFERENCIA_INICIAL' if i==1 else 'COMPARADO',int(mudou),int(mudou),int(mudou),2*int(mudou),int(mudou),'a'*64]],
            'BasesPorExecucao':[
                [run,'102_COMPLEMENTARES',data,'CONCLUIDO_COM_PENDENCIAS',40 if i==1 else 42,0 if i!=2 else 2,0 if i!=2 else 1,0,1,'AGUARDANDO_ENVIO_MANUAL'],
                [run,'102_PAGOS',data,'CONCLUIDO_COM_PENDENCIAS',10 if i==1 else 11,1 if i==2 else 0,0,0,0,'AGUARDANDO_ENVIO_MANUAL'],
                [run,'473',data,'CONCLUIDO_COM_PENDENCIAS',3,int(mudou),int(mudou),int(mudou),0,'NAO_SE_APLICA']],
            'Alteracoes473':eventos,
            'Arquivos':[[run,'102_Complementares_EXEMPLO.xlsx',25000,'b'*64,'LOCAL',''],[run,'102_Pagos_EXEMPLO.xlsx',15000,'c'*64,'LOCAL','']]
        }
        reservas={n:{'inicio':len(abas[n])+1,'quantidade':len(linhas)} for n,linhas in tabelas.items()}
        for n,linhas in tabelas.items():
            abas[n].extend(linhas)
        abas['Importacoes'].append([run,str(i)*64,'CONCLUIDO',data,data,json.dumps(reservas,separators=(',',':'))])
    abas['Revisoes473'].append(['rev_exemplo','evt_'+'4'*64,'CONCLUIDO','analista@empresa.test','2026-12-02T09:00:00-03:00','Exemplo de análise registrada. Dados fictícios.'])
    return {'formato':'ssw.central.snapshot/1','consultado_em':'2026-12-03T12:00:00-03:00','abas':abas}


if __name__=='__main__':
    p=Path(__file__).parent/'exemplos'/'dados_demo.json'
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(criar_demo(),ensure_ascii=False,indent=2),encoding='utf-8')
    print('Exemplo fictício gerado.')
