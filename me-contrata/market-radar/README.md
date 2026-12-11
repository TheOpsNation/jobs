# Market Radar

O que as vagas de infraestrutura no Brasil pedem, com recorte de Platform Engineering.

## Status

Radar #001 em preparação: coleta e marcação automática prontas, **revisão humana pendente**. Nenhum resultado publicado.

## Fontes

Issues dos boards [DevOps-Brasil/Vagas](https://github.com/DevOps-Brasil/Vagas), [backend-br/vagas](https://github.com/backend-br/vagas) e [nerdzao/vagas](https://github.com/nerdzao/vagas), todos com licença MIT no repositório. A licença do repositório não garante que o autor podia licenciar o texto do anúncio; por isso o Radar publica só agregados, classificação e link.

Não há raspagem de LinkedIn, Indeed ou Gupy. Perfis do Me Contrata não entram em análises.

## Método

1. **Janela:** issues criadas de 11/12/2025 a 10/12/2026 (UTC), abertas ou fechadas.
2. **Inclusão:** todas as do DevOps-Brasil; nos outros boards, as que têm termo de infraestrutura no título.
3. **Repostagem:** mesmo título e mesma empresa ou link, em até 60 dias, conta uma vez. Texto quase idêntico do mesmo autor é sinalizado para decisão humana.
4. **Competências:** vocabulário em [`roadmaps/skills.yaml`](https://github.com/TheOpsNation/roadmaps/blob/main/skills.yaml), casado por palavra inteira.
5. **Nível:** pela seção do anúncio: obrigatória, desejável ou citada. Benefícios e instruções de candidatura são ignorados.
6. **Revisão:** uma pessoa confere cada vaga antes de qualquer número ser publicado, anotando ids errados, faltando e com nível errado. A precisão é 1 − (errados + nível errado) / marcações, com mínimo de 90%.
7. **Como se mostra:** sempre `n de N`; percentual só com N de 30 ou mais; células com menos de 5 ficam ocultas; cada indicador aparece também sem o autor que mais publicou.

Não haverá tendência mensal, faixa salarial nem afirmação sobre o mercado inteiro.

## Reproduzir

```
python radar.py collect <pasta-fora-do-repositorio>
python radar.py mark <snapshot.json> <skills.yaml> <pasta-fora-do-repositorio>
python -m unittest test_radar
```

Só a biblioteca padrão do Python e o GitHub CLI autenticado. Os textos dos anúncios e as planilhas de revisão **não são versionados**. O registro de cada coleta fica em [`runs/`](runs/): consultas, licenças e o hash do arquivo coletado.

A coleta depende do que está nos boards no momento: issues editadas ou apagadas mudam o resultado. Os números de uma edição se reproduzem a partir do arquivo coletado, não de uma nova coleta.
