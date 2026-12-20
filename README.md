<p align="center">
  <img src="custom_components/pakkesporing/brand/logo@2x.png" alt="Pakkesporing" width="480">
</p>

# Pakkesporing

Følg dine pakker fra **PostNord**, **Bring** og **GLS** direkte i Home Assistant.

- Én sensor pr. pakke med status, seneste hændelse, forventet levering, afhentningssted og historik
- Fragtfirmaet findes automatisk ud fra trackingnummeret (eller vælg det selv)
- Tilføj pakker fra dashboardet (tekstfelt), via tjenesten `pakkesporing.add_parcel` eller fra en automation
- Finder trackingnumre i dine e-mails og tilføjer pakkerne automatisk (via IMAP-integrationen)
- Hændelsen `pakkesporing_status_changed`, når en pakke skifter status, til notifikationer
- Leverede pakker fjernes automatisk efter et antal dage (kan slås fra)
- Leverede og returnerede pakker hentes ikke igen, så der bruges ingen unødige API-kald

## Installation

**Marketplace (HACS):** [![Åbn i Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Tntdruid&repository=pakkesporing&category=integration)

Eller i Marketplace: ⋮ → *Custom repositories* → `https://github.com/Tntdruid/pakkesporing` (type *Integration*). Installér *Pakkesporing* og genstart Home Assistant.

**Manuelt:** Kopiér `custom_components/pakkesporing` til `config/custom_components/` og genstart.

Gå derefter til **Indstillinger → Enheder og tjenester → Tilføj integration → Pakkesporing**.

## API-nøgler

| Fragtfirma | Hvad skal bruges | Hvor |
|---|---|---|
| PostNord | API-nøgle (gratis) | [developer.postnord.com](https://developer.postnord.com): opret en app og abonnér på *Track and Trace* |
| Bring | Mybring-e-mail + API-nøgle (gratis) | [mybring.com](https://www.mybring.com/useradmin/account/settings/api) → Kontoindstillinger → API |
| GLS | Intet | Eksperimentel: bruger GLS' offentlige sporingsside |

Lad felterne stå tomme for de fragtfirmaer, du ikke bruger. Nøglerne kan ændres senere under **Konfigurér**.

> **GLS:** GLS har ikke en åben API, og deres sporingsside er begyndt at henvise automatiske opslag til en
> API-registrering. Virker GLS ikke hos dig, vises fejlen i pakkens `error`-attribut. Resten af integrationen
> påvirkes ikke.

## Status

| Tilstand | Betydning |
|---|---|
| `registered` | Registreret, ikke afsendt endnu |
| `in_transit` | Undervejs |
| `out_for_delivery` | Ude til levering |
| `ready_for_pickup` | Klar til afhentning |
| `delivered` | Leveret |
| `returned` | Returneret |
| `exception` | Problem (forsinket, kunne ikke leveres …) |
| `not_found` | Ikke fundet endnu (nyoprettede numre er ofte ikke synlige i nogle timer) |

## Entiteter

Alle entiteter ligger på enheden **Pakkesporing**:

- **Pakke-sensorer**: én pr. pakke, navngivet efter pakken
- **Aktive pakker**: antal pakker undervejs, med en liste i attributten `parcels`
- **Tilføj pakke** (tekst): skriv `nummer` eller `nummer;navn`. Mellemrum i nummeret ignoreres
- **Opdater pakker** (knap)

## Find pakker i e-mail

Pakkesporing kan selv finde trackingnumre i dine mails og begynde at spore dem.

1. Sæt Home Assistants **IMAP**-integration op med din mailkonto (Gmail kræver en app-adgangskode), fx med
   søgningen `UNSEEN`.
2. Gå til **Pakkesporing → Konfigurér** og vælg kontoen under **Find pakker i e-mail**.

Hver ny mail hentes i fuld længde med `imap.fetch` og gennemsøges. Et nummer tages med, når det er:

- et internationalt postnummer (`RR123456785DK`) eller et SSCC-nummer (`00370…`) med gyldigt kontrolciffer,
- et nummer i et sporingslink på fragtfirmaets egen side, eller
- et langt nummer (fx GLS) med et ord som *pakke*, *forsendelse*, *track* eller *sporing* tæt på.

Numre lige efter *ordre*, *faktura*, *kunde*, *telefon* o.l. ignoreres. Pakken får afsenderens navn (fx *Zalando*).
Hver mail behandles kun én gang, og pakker du har fjernet, bliver ikke tilføjet igen fra en mail.
Tilføjer du dem selv igen, spores de som normalt.

Når en pakke findes i en mail, sendes hændelsen `pakkesporing_parcel_found` (med `tracking_number`, `name`,
`sender` og `subject`). Sensorens attribut `source` er `email`.

## Tjenester

```yaml
action: pakkesporing.add_parcel
data:
  tracking_number: "00370712345678901234"
  name: "Nye løbesko"
  # carrier: postnord   # valgfri: postnord | bring | gls
```

`pakkesporing.remove_parcel` (med `tracking_number`) og `pakkesporing.refresh` findes også.

## Eksempler

**Notifikation når en pakke skifter status**

```yaml
automation:
  - alias: "Pakke: statusændring"
    triggers:
      - trigger: event
        event_type: pakkesporing_status_changed
    conditions:
      - condition: template
        value_template: "{{ trigger.event.data.new_status in ['out_for_delivery', 'ready_for_pickup', 'delivered'] }}"
    actions:
      - action: notify.mobile_app_din_telefon
        data:
          title: "📦 {{ trigger.event.data.name }}"
          message: "{{ trigger.event.data.status_text }}"
```

## Udvikling

Carrier-klienterne i `custom_components/pakkesporing/api/` har ingen afhængighed af Home Assistant og kan testes direkte:

```bash
pip install pytest pytest-asyncio aiohttp tzdata
pytest
```

Logoet ligger som SVG i `assets/`. Kør `python assets/render.py` (kræver `resvg_py` og `pillow`) for at gendanne PNG-filerne i `brand/`.

Et nyt fragtfirma tilføjes med en klasse i `api/`, der arver fra `Carrier` og implementerer `_fetch` og `parse`. Registrér den derefter i `api/__init__.py` og evt. i `api/detect.py`.
