![MAPro](capa-mapro-animado.gif)

# MAPro - Web Scraping

<a href="README.pt-BR.md"><img src="https://img.shields.io/badge/Ler%20em-Portugu%C3%AAs-2ea44f?style=for-the-badge" alt="Ler em Português"></a>

Find businesses on Google Maps by state, city, neighborhood and niche, with a built-in CRM: results land in a selection area, and only what you pick enters the sales funnel. It is made for Brazil, and the screens are in Portuguese.

[![Use now](https://img.shields.io/badge/Use%20now-open%20MAPro-2ea44f?style=for-the-badge)](https://mapro.gazire.com.br/)

Open it and use it, nothing to install: https://mapro.gazire.com.br/

![MAPro screen: map with the neighborhood outline on the left and businesses with separated information on the right](prova-mapa.png)

## Get your own

Each person can have their own MAPro on GitHub:

1. Open https://github.com/gazzire/MAPro
2. Press **Fork** to copy MAPro to your own GitHub account.
3. In your repository settings, turn on **Pages** on the **main** branch, **docs** folder.
4. Delete **docs/CNAME** from your copy: it holds the author's address.
5. Your address is **user.github.io/MAPro**, with your user name in place of user.

Each person has their own copy and data, kept in their browser and machine, with no MAPro account and nobody else's data mixed in.

## How it works

Google comes first, then the Brazilian Federal Revenue (Receita Federal). You fill in state, city, neighborhood and niche, all four required, and MAPro searches Google Maps one neighborhood at a time. Only the businesses you pick are created in the CRM, and the Receita data is matched into the same record. There is no spreadsheet in between: you only get one through the download button.

The main file is called gleads.py, the internal name of the first version.

## State, city, neighborhood and niche

The four are required together. Without a niche the search does not start, and the screen says why. The niche is stored in each business, and the funnel can filter by it. To sweep several neighborhoods of the same city, separate them with commas, for example: Savassi, Lourdes, Centro.

The choice cascades: pick the state and its cities appear (from IBGE); pick the city and its known neighborhoods appear (from OpenStreetMap), with a free field for one that is not listed. The lists are kept in the browser.

Postal code (CEP) is checked behind the scenes. When the neighborhood registered at Receita differs from the one of the CEP, the card shows both and works with the CEP one. A business without a CEP, or with one not found, is marked as place not checked.

The Google Maps query is built as: niche, neighborhood, city and state.

## How to run

One command in the project folder installs what is missing, free, and starts the local screen with the Google collector.

Linux:

```
bash ligar.sh
```

Windows: double-click `ligar.bat`.

Then open http://127.0.0.1:8765 in the browser. Ctrl+C stops it.

To load sample businesses, marked as samples:

```
python3 gleads.py prova
```

## First search

1. Fill in the state, for example MG.
2. The city, for example Belo Horizonte.
3. The neighborhood, for example Savassi. You can queue several with commas.
4. The niche, for example dental clinic (in Portuguese: clínica odontológica).
5. What you want to sell, for example website and marketing for clinics.
6. Press **Fazer a consulta**. Each business found enters the funnel at the first stage, with a score and the reason.

Ready-made messages carry nobody's name. Write yours once in **Como você se apresenta** (how you introduce yourself), under the message templates.

No collector address comes built in. Each person creates their own (`docs/SERVIDOR.md`) and pastes the address on the page, once per browser.

## The screen

The embedded Google map is on the left, no paid key needed. The neighborhood outline is not guaranteed: if Google does not recognize the neighborhood as a place, the map shows the region without the line, and the screen says so.

On the right are the businesses, each with labeled blocks: website (yes, no, or social network only, which does not count), phone, WhatsApp (when the phone is a mobile, with a link to open the chat by hand), social media, e-mail, rating and number of reviews, opportunity score with reasons, funnel stage and do-not-contact mark. Clicking a business points the map to it.

## The funnel

Stages: New, Qualified, Contacted, Replied, Meeting, Customer, Discarded.

Each card keeps name, phone, website, e-mail and Instagram when found, address, category, rating, reviews, state, city, neighborhood, niche, source, collection date, score and reason, next action, prepared message and full history.

The score goes from 0 to 100 and the reason is visible on the card: no real website (Instagram, Facebook, Linktree and WhatsApp do not count), weak rating, few reviews, no Instagram, and mobile phone for WhatsApp.

A business is not added twice: it is checked by its Maps place code and by phone. Whoever asked not to be contacted leaves every contact list. The message is prepared on each card and is only sent after your own review: there is no automatic sending or bulk WhatsApp.

Each card shows four signals up front: Instagram, WhatsApp, website and opportunity score.

## The collector: a local robot with a real browser

- Visible browser, not signed in to any Google account.
- One neighborhood at a time, in a queue.
- Low hourly limit by default: 60 business pages per hour (change with `MAPRO_LIMITE_HORA`). When reached, the batch stops and can be resumed.
- Human-paced pause between pages.
- On a CAPTCHA or block page it stops at once, shows the window and waits for you. It never bypasses it and never uses disguises, rotating addresses or fake accounts.
- Only the needed fields. No mass collection of written reviews or photos.
- Fast mode reads only the result list. Detailed mode opens each page and visits the business website for e-mail, Instagram and Facebook.
- Progress is saved and shown on screen.

## Everything you get

- Search by state, city, neighborhood and niche, neighborhood queue, fast and detailed modes.
- Map plus business cards, with opening hours and advertising signals when the page shows them, without making data up.
- CRM with funnel, drag and drop, history, next action, tags and owner per business.
- Follow-up agenda with late, today and upcoming items.
- Search by name and phone, and combined filters.
- Import of an existing list from a text spreadsheet file, without duplicates.
- One-touch backup and restore.
- Report by neighborhood and niche: without website, contacted, replied, became customers.
- Editable message templates by niche.
- Spreadsheet download button (opens in Excel), only when you want it.
- In-app help, large text, light and dark themes, and new version notice without downloading anything on its own.
- Free, with no MAPro account and no paid key. Google only, no Instagram scraping.

## CNPJ lookup at Receita Federal

In **Ver tudo** of a business, type its CNPJ (Brazilian company number) and press **Consultar na Receita**. The lookup is free through BrasilAPI, which serves Receita Federal open data. The card shows the two sources side by side: **Google, the storefront** and **Receita Federal, the official record** (legal name, trade name, status, activity, opening date, size, address and contact). Differences are flagged. No partner data or personal tax ID (CPF) is shown.

**Only active companies stay.** Any other status leaves the funnel and goes to a separate list with the reason. A business not yet looked up is marked as status not checked. Individual micro-entrepreneurs (MEI) are told apart from other companies, with badge, filter and separate count.

## Official databases

The **Bases oficiais** tab keeps three lists apart, each from its free official source:

- **Gas stations** (ANP), by brand, with unbranded stations as their own category.
- **Schools** (Inep), public (municipal, state, federal) and private, with teaching stage.
- **Hospitals** (CNES, Ministry of Health), public, philanthropic and private, with beds and ICU.

The national files are too large for the web page: the local app downloads the official source and slices it by state and city, and the web page imports the sliced file. A selected item enters the CRM labeled with its source, and is flagged when it is in the official list but has no Google page.

Sources: [ANP fuel retailers](https://www.gov.br/anp/pt-br/centrais-de-conteudo/dados-abertos/dados-cadastrais-dos-revendedores-varejistas-de-combustiveis-automotivos), [Inep school catalog](https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/inep-data/catalogo-de-escolas) and [CNES open data](https://dadosabertos.saude.gov.br/dataset?tags=CNES). If a source does not answer, MAPro says so and file import keeps working.

## Honest limits

- Scraping Google Maps may go against Google's terms. No design that collects Google data in volume is risk free. This one stays at the lightest use: not signed in, one neighborhood at a time, low limit, pauses and stop on CAPTCHA. The remaining risk is a temporary block of your internet address.
- In the environment where it was built, the network blocked direct access to Google Maps: page reading was proven with a saved sample page and the full flow with sample data.
- Business phones and e-mails may be personal data under Brazil's privacy law (LGPD): use them only for legitimate commercial contact, respect opt-outs and keep the source and date, as the card already does.
- Real Google collection runs in the local app, on your machine. The web page keeps data in your browser and looks up CNPJ at the free source.

## Your data stays with you

On the web page, everything is kept in your browser, with no account and no server receiving data. In the local app, everything is in the database on your machine (`gleads.db`); copy that file to keep your funnel. To move to another device, download the backup under Tools and restore it there.

## Installable package

MAPro is also a Python package named `mapro` (name checked as free on 2026-12-26). After the account owner publishes it:

```bash
pip install mapro
mapro
```

The browser collector is optional: `pip install "mapro[coletor]"` and then `playwright install chromium`. The publishing steps, with no stored key, are in `docs/PUBLICACAO.md`.

## Idea and road map

1. First real Google search: the path is ready; it needs your choice of place and niche and the machine that will collect.
2. Automatic matching of Google and Receita by name, address and phone, with visible confidence and your confirmation when it is low or medium: done.
3. One-touch update of the official databases in the local app, with their date on screen: done.
4. Ready message by sector, always a draft for review: done.
5. First use in one minute, with short guided steps: done.
6. A real use case with measured results: depends on item 1 and on whoever uses it. No case or result is made up here.

## Files

- `gleads.py`: collection, checking, score, CRM and screen.
- `mapro_regras.py`: pure rules. `mapro_fontes.py`: IBGE, OpenStreetMap and ViaCEP.
- `testes.py`: automated tests (`python3 testes.py`).
- `gerar_prova.py` and `gerar_prova_mapa.py`: draw `prova.png` and `prova-mapa.png` from the database. They are drawings from the data, not browser or Google Maps screenshots.
- `prova_ficha.html`: sample business page used in the reading tests.
- `requirements.txt`: the only dependency, Playwright, free.
- `ligar.sh` and `ligar.bat`: one-command install and start.
- `docs/index.html`: the web page for GitHub Pages, phone and computer.

## License

MIT, free for everyone. See `LICENSE`.
