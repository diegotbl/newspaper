# Nuntius Aurorae

Jornal diário pessoal, em inglês, com até 3 páginas A4, montado toda madrugada
e entregue por e-mail em PDF. A especificação do produto está no Claude Doc
"Jornal Diário Personalizado — Especificação do Produto".

## Como funciona

```
tarefa agendada do Claude Code (≈ 04:00)
  ├─ python -m nuntius context          contexto da edição (data, número, janela, pausa)
  ├─ Claude lê o Google Calendar  ──►   inputs/agenda_raw.json
  │     ├─ python -m nuntius travel       cidade do dia (viagem) → Tempo e cabeçalho
  │     └─ python -m nuntius agenda
  ├─ python -m nuntius weather          Tempo: Open-Meteo (reserva: MET Norway), hora a hora até 10h de amanhã + 7 dias
  ├─ python -m nuntius quote            Citação: ponto de Caminho que não saiu recentemente
  ├─ python -m nuntius weight           Peso (quartas e domingos): Google Health API, tendência ± incerteza e fase (legenda)
  ├─ python -m nuntius fx               Câmbio (segundas): dólar PTAX do Banco Central, semana anterior
  ├─ Claude lê o Gmail            ──►   inputs/email_raw.json ──► python -m nuntius email
  ├─ Claude lê a foto da folha    ──►   inputs/votes_raw.json ──► python -m nuntius feedback
  ├─ Claude pesquisa notícias     ──►   inputs/news.json + inputs/editorial.json
  ├─ python -m nuntius build             editor (regras) + Typst (mede, diagrama, confere ≤ 3 páginas)
  ├─ Claude envia o PDF pelo Gmail
  └─ python -m nuntius commit --sent    grava o histórico (notícias e citações publicadas)
```

O roteiro completo da tarefa diária está em [`prompts/daily-edition.md`](prompts/daily-edition.md).

Todo módulo entrega o mesmo contrato (`nuntius/contract.py`): candidatos com
título, corpo em três tamanhos (`short`, `medium`, `long`), relevância e
fontes, mais metadados da edição (dia litúrgico, cidade). Um módulo que falha
não derruba a edição: ela sai sem ele e o rodapé avisa o que faltou.

## Diagramação

O Python nunca chuta a altura de um texto. O fluxo é:

1. O Typst mede cada peça (cada notícia em cada tamanho e estilo, o Tempo, a
   Agenda, a citação) com as fontes e larguras reais.
2. O editor (`nuntius/editor.py`) escolhe um modelo de capa do catálogo e
   preenche os blocos com notícias inteiras:
   - `lead`: manchete grande em 2 colunas + coluna lateral + 2 colunas abaixo.
     Se a manchete for longa, ela encurta (sem "Continued on page 2").
   - `trio`: três notícias equivalentes abrindo as três colunas.
   As notícias ficam só na capa (`news.front_page_only: true`): as que não
   cabem, as menos relevantes, ficam de fora.
3. Páginas internas: Tempo → Agenda → E-mail → Peso → folha de votos →
   Citação, só se sobrar espaço na última página. (Com `front_page_only: false`,
   as notícias que sobram da capa continuam em 3 colunas antes do Tempo.)
4. Se passar de 3 páginas, encurta (long → medium → short), depois corta as
   notícias menos relevantes. Nunca acrescenta página.
5. Renderiza e confere o número de páginas do PDF.

## Configuração

Tudo em [`config/newspaper.yaml`](config/newspaper.yaml): horário de entrega,
fuso, cidade padrão, pausas (`generation.pauses`), liga/desliga da geração,
e-mail de destino, impressão, calendários da Agenda, temas e fontes de
notícias, limite de notícias e o estilo tipográfico.

## Tipografia

Fontes livres (SIL Open Font License) em `fonts/`, com três combinações para
testar impressas (`layout.style` ou `--style`):

| estilo | nome do jornal | texto | títulos |
|---|---|---|---|
| `classic` (padrão) | Chomsky | Libre Caslon Text | Playfair Display |
| `victorian` | UnifrakturMaguntia | Old Standard TT | Old Standard TT |
| `telegraph` | Chomsky | Old Standard TT | Playfair Display Black |

Dados e legendas usam Libre Franklin. As versões estáticas de Libre Caslon,
Playfair Display e Libre Franklin foram geradas das fontes variáveis do
Google Fonts com `fonttools varLib.instancer`.

## Uso local

```bash
pip install -r requirements.txt
python -m nuntius context --date 2026-12-06
python -m nuntius weather --date 2026-12-06 --raw-file tests/fixtures/open_meteo_sample.json
python -m nuntius build --date 2026-12-06 --style victorian
python scripts/preview.py editions/2026-12-06/nuntius-aurorae-2026-12-06.pdf /tmp/preview
pip install pytest pypdfium2 && python -m pytest
```

## Citações (Caminho)

O texto de Caminho não vem no repositório pronto: rode uma vez, de uma máquina
com acesso a escriva.org, `pip install beautifulsoup4 && python scripts/import_caminho.py`.
Ele grava `data/quotes/caminho.json` (999 pontos, em português). Uso pessoal,
repositório privado, sem publicar. Até lá o módulo de citação fica de fora da
edição, sem erro.

## Fase 2

- **Viagem:** a sessão marca `city` nos eventos em outra cidade; `nuntius travel`
  escolhe a cidade do dia (> 50 km da padrão) e o Tempo e o cabeçalho seguem.
- **E-mail:** só remetente, assunto e uma linha do que fazer, dos e-mails das
  últimas 24 h que pedem ação. Se nenhum pede, o módulo não sai (`omit_when_empty: true`,
  opção que serve para qualquer módulo cuja saída marque o candidato como `empty`).
- **Peso:** duas vezes por semana (quartas e domingos), lido do app Google Health pela Google Health API, com a mesma
  análise do `analyze.py` do Diego com um ajuste: a regressão robusta Huber (corte 1,345 × MAD, meia-vida
  de 14 dias) roda nas pesagens diárias dos últimos 21 dias corridos, e a média móvel de 7 dias
  fica só no gráfico e no peso corporal; assim a incerteza da inclinação é honesta. Sem recomendação de calorias: uma
  legenda de fases em % do peso por semana (cutting agressivo, cutting, cutting lento, manutenção,
  ganho enxuto, bulking moderado, bulking agressivo) marca em qual a tendência atual cai.
- **Folha de votos:** no fim do jornal, uma linha por notícia (MORE / LESS /
  WEAK). Mande a foto da folha no chat do projeto no Claude.
  `nuntius feedback` atualiza `state/interests.yaml` (editável à mão).
- **Recomendação:** a relevância das notícias é ajustada pelo perfil (peso por
  tema, nota por tag) e os pedidos "more about" viram buscas extras.
- **Frequências:** `weekdays`, `times_per_week`, `every_days` e o gatilho
  `exception_relevance`.
