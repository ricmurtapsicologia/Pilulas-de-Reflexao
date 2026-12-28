# Pílulas de Reflexão — release candidata 4.1.0

Baseline de rollback: `1822dc2ee1a9ebae66eb29517036c6b90d7b1120`.
Destino canônico: GitHub Pages original, sem banco de dados/conta/serviço novo.
Branch candidata: `deoa/pilulas-v4-editorial`. Não promover antes dos gates técnicos.

## Alterações
- 20 IDs e links históricos preservados; 20 temas complementares, total 40.
- Identidade RPD, leitura editorial, três entradas na página inicial e quatro atalhos no rodapé.
- Seis temas fotográficos com duas resoluções locais; licenças e fontes em `assets/photos/credits.json`.
- Remoção da telemetria externa; limpeza seletiva do histórico local; escuta não equivale à prática concluída.
- Áudio: preservação dos dez masters N3; geração incremental dos outros trinta somente na candidata, com metadados, transcrições de roteiro e verificação de integridade.
- Workflows legados de dez áudios passam a verificar somente; nenhum workflow de síntese escreve em main.

## Quality gates
`python scripts/validate.py`, `npm run validate`, `python scripts/validate_n3_release.py --require-complete`,
validação HTML e smoke browser responsivo. A conferência da mídia valida codec, duração, identidade e decodificação;
não representa escuta humana ou certificação clínica.

## Rollback
Preservar a ancestralidade da baseline. Reverter a publicação em novo commit que restaure a árvore da baseline,
sem reescrever histórico e sem deletar dados locais do visitante. Verificar GitHub Pages, links legados e reprodução.
