# Changelog

## 0.2.0 - 2026-12-20

- Find pakker i e-mail: vælg en IMAP-konto, så scannes nye mails for trackingnumre, og pakkerne tilføjes automatisk
- Genkendelse via kontrolcifre (S10, SSCC), sporingslinks på fragtfirmaets side og sporingsord tæt på nummeret
- Ordre-, faktura- og telefonnumre ignoreres; hver mail behandles kun én gang
- Fjernede pakker tilføjes ikke igen automatisk
- Ny hændelse `pakkesporing_parcel_found` og attributten `source` på pakke-sensorerne

## 0.1.0 - 2026-12-04

- Første version: sporing af pakker fra PostNord, Bring og GLS (eksperimentel)
- Automatisk genkendelse af fragtfirma ud fra trackingnummer
- Sensor pr. pakke, oversigtssensor, tekstfelt til at tilføje pakker og opdateringsknap
- Tjenesterne `add_parcel`, `remove_parcel` og `refresh` samt hændelsen `pakkesporing_status_changed`
- Automatisk fjernelse af leverede pakker
- Dansk og engelsk oversættelse samt logo/ikon
