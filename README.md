# SolarEdge V2 voor Home Assistant

Custom integratie voor de SolarEdge Monitoring API V2. De V1-API is per 1 november 2026 uitgeschakeld.

Koppelen gebeurt via **Sign in with SolarEdge** (Site Access). De eigenaar van de installatie logt in bij SolarEdge en keurt de toegang goed. Eén goedkeuring koppelt één site.

## Installatie

1. Kopieer `custom_components/solaredge_v2` naar `config/custom_components/`, of voeg deze repo toe als custom repository in HACS (of de Marketplace van Home Assistant 2026.11 en later).
2. Herstart Home Assistant.

## SolarEdge-app aanmaken

1. Maak een account aan op developer.solaredge.com en maak een **Site Access**-app met scope `SITE_DATA`.
2. Zet de **Allowed Redirect URL** op de callback van jouw Home Assistant:

   `https://<jouw-externe-url>/api/solaredge_v2/callback`

   Gebruik je Nabu Casa, dan is dat je Nabu Casa-adres. Anders een externe HTTPS-URL die naar je Home Assistant wijst.
3. Kopieer het client-ID en het client-secret.

## Home Assistant instellen

1. Ga naar Instellingen > Apparaten en diensten > Application credentials en voeg de SolarEdge V2-credentials toe (client-ID en client-secret).
2. Voeg de integratie SolarEdge V2 toe en kies **Sign in with SolarEdge**.
3. Log in bij SolarEdge en keur de site goed. Je wordt automatisch teruggestuurd.

## Sensoren

- **Production today** (kWh): de productie van vandaag, gelezen uit de overview.
- **Consumption today** en de meter-sensoren (naar net, zelfverbruik, naar batterij, van PV, van batterij, van net): alleen als je installatie die waarden rapporteert.

De integratie leest geen batterijdata via SolarEdge. Een batterij die via een P1-meter is aangesloten, komt uit een andere integratie.

## Polling en credits

- Standaard elke 30 minuten. Elke poll kost 1 credit, dus ongeveer 1.440 per maand.
- Het gratis plan van SolarEdge geeft 2.000 credits per maand. Dat past.

## Let op

- Het refresh-token verloopt na 14 dagen zonder gebruik. De integratie vernieuwt het bij elke poll, dus dat gebeurt niet zolang ze draait.
- De API-key-route van SolarEdge is uitgeschakeld en wordt niet meer ondersteund.
- Het actuele vermogen van de SolarEdge-app is niet beschikbaar via de V2-overview. Dat is nog open.
- Getest op één SolarEdge-installatie. Gebruik de debug-logs (`custom_components.solaredge_v2`) als sensoren leeg blijven.
