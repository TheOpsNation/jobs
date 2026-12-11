# Market Radar

O que as vagas de infraestrutura no Brasil pedem, com recorte de Platform Engineering. [← Jobs](../../README.md)

**Status:** Radar #001 em preparação. Coleta e marcação automática prontas, **revisão humana pendente**. Nenhum resultado publicado.

## O que tem aqui

| Arquivo | Conteúdo |
| --- | --- |
| [radar.py](radar.py) | Coleta, validação do vocabulário e marcação |
| [test_radar.py](test_radar.py) | Testes |
| [runs/](runs/) | Registro de cada coleta: consultas, licenças e hash do arquivo |

## Como usar

Requer Python 3 e [GitHub CLI](https://cli.github.com/) autenticado.

```
cd me-contrata/market-radar
python -m unittest test_radar
python radar.py collect <pasta-fora-do-repositorio>
python radar.py mark <snapshot.json> <skills.yaml> <pasta-fora-do-repositorio>
```

O `skills.yaml` está em [roadmaps](https://github.com/TheOpsNation/roadmaps/blob/main/skills.yaml). Textos de anúncios e planilhas de revisão **não são versionados**. Uma nova coleta pode dar outro resultado, porque issues mudam: os números se reproduzem a partir do arquivo coletado.

## Método

1. **Fontes:** issues de [DevOps-Brasil/Vagas](https://github.com/DevOps-Brasil/Vagas), [backend-br/vagas](https://github.com/backend-br/vagas) e [nerdzao/vagas](https://github.com/nerdzao/vagas), com licença MIT no repositório. Sem raspagem de LinkedIn, Indeed ou Gupy.
2. **Janela:** issues criadas de 11/12/2025 a 10/12/2026 (UTC), abertas ou fechadas.
3. **Inclusão:** todas as do DevOps-Brasil; nos outros, as que têm termo de infraestrutura no título.
4. **Repostagem:** mesmo título e mesma empresa ou link, em até 60 dias, conta uma vez. Texto quase idêntico do mesmo autor é sinalizado.
5. **Competências:** vocabulário do `skills.yaml`, por palavra inteira.
6. **Nível:** obrigatória, desejável ou citada, pela seção do anúncio. Benefícios e instruções de candidatura são ignorados.
7. **Revisão:** uma pessoa confere cada vaga e anota ids errados, faltando e com nível errado. Precisão = 1 − (errados + nível errado) / marcações, com mínimo de 90%.
8. **Exibição:** sempre `n de N`; percentual só com N de 30 ou mais; células com menos de 5 ficam ocultas; cada indicador aparece também sem o autor que mais publicou.

Publicamos só agregados, classificação e link, porque a licença do repositório de origem não garante a do texto do anúncio. Não há tendência mensal, faixa salarial nem afirmação sobre o mercado inteiro.

## Contribua

Achou um erro no método ou uma competência faltando? Abra uma [issue](https://github.com/TheOpsNation/jobs/issues).
