# Rapport de réalisation et résultats

Le laboratoire conteneurisé a été exécuté et vérifié sur le PC Windows. Les mesures de fonctionnement proviennent du simulateur de la station, interrogé par l’IHM Node-RED à 1 Hz. Zeek a observé les lectures `READ_COILS` et `READ_INPUT_REGISTERS` traversant la passerelle entre `10.10.20.30` et `10.10.10.10`. FastAPI a reçu les mesures et les événements, PostgreSQL a conservé les observations, et Streamlit a exposé l’investigation.

## Vérification de bout en bout

| Scénario annoté | Alerte réseau | Alerte procédé | Incident corrélé |
| --- | --- | --- | --- |
| S0 · Régime de référence | — | — | — |
| S1 · Profil de lectures atypique, journal synthétique | Oui | — | — |
| S2 · Dérive de pression simulée | — | Oui | — |
| S3 · Épisode combiné | Oui | Oui | Oui |

Le dossier S3 contient 56 observations sources et les explications des deux modèles. Le fichier [verification.json](../artifacts/verification.json) contient le contrôle des quatre scénarios, un échantillon de mesure et la transaction Zeek observée en direct. Le [jeu annoté JSONL](../artifacts/dataset.jsonl) contient les paramètres temporels, l’actif, les observations et la vérité terrain du rejeu.

### Captures du laboratoire

![IHM Node-RED de la station de traitement d’eau](../artifacts/hmi.png)

*Figure 1 — IHM Node-RED pendant une lecture Modbus active. Le réservoir, les mesures et les actionneurs sont simulés.*

![Courbes de télémétrie du procédé dans Streamlit](../artifacts/procede.png)

*Figure 2 — Évolution du niveau, de la pression et du débit observés par l’IHM.*

![Événements Modbus capturés par Zeek dans le laboratoire](../artifacts/reseau-zeek.png)

*Figure 3 — Lectures Modbus capturées par Zeek sur le réseau du laboratoire.*

![Vue d’ensemble SOC et alertes récentes](../artifacts/soc.png)

*Figure 4 — Tableau de bord SOC avec les alertes récentes, les incidents corrélés et l’inventaire des actifs suivis.*

![Dossier d’investigation du scénario S3](../artifacts/investigation.png)

*Figure 5 — Incident S3 issu du rejeu synthétique, avec les scores réseau et procédé et la chronologie de leurs preuves.*

## Évaluation sur 90 fenêtres de test synthétiques

| Modèle / cible | Précision | Rappel | F1 | PR-AUC | Faux positifs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Isolation Forest + écart à la référence · réseau | 93,8 % | 100 % | 0,968 | 1,000 | 2 / 60 |
| Isolation Forest + écart à la référence · procédé | 93,8 % | 100 % | 0,968 | 1,000 | 2 / 60 |
| Corrélation · S3 dans une même fenêtre | 93,8 % | 100 % | 0,968 | 1,000 | 1 / 75 |
| Random Forest · réseau | 100 % | 100 % | 1,000 | 1,000 | 0 / 60 |
| XGBoost · réseau | 100 % | 100 % | 1,000 | 1,000 | 0 / 60 |
| Autoencodeur LSTM · procédé | 93,8 % | 100 % | 0,968 | 1,000 | 2 / 60 |

Les répartitions chronologiques sont 220/80/90 pour Isolation Forest et LSTM, et 180/60/90 pour Random Forest et XGBoost. Tous les modèles sont comparés sur les mêmes 90 fenêtres de test. Random Forest et XGBoost identifient les 30 fenêtres positives du jeu réseau, avec 0 faux positif sur 60 fenêtres négatives. Les deux modèles supervisés restent à égalité dans cette expérience. Le seuil de reconstruction LSTM est fixé au 99ᵉ centile de la période de validation normale. Sur l’exemple XGBoost le mieux classé, la contribution TreeSHAP dominante est le nombre de requêtes. Pour l’autoencodeur, le canal de pression domine l’erreur de reconstruction de l’exemple le mieux classé. L’exactitude figure dans les résultats JSON. [Évaluation des baselines](../artifacts/evaluation.json) · [Évaluation avancée](../artifacts/advanced-evaluation.json)

Lorsque la cible est la détection de n’importe quelle anomalie S1 à S3, la branche réseau détecte 30 épisodes sur 45 et la branche physique en détecte 31 sur 45. Signaler une alerte lorsque l’une des branches dépasse son seuil détecte les 45 épisodes, avec trois faux positifs sur 45 fenêtres S0. Réserver un dossier hybride aux anomalies concordantes répond à une cible différente, l’investigation des épisodes combinés.

Les fenêtres durent 10 secondes. Le service examine les fenêtres closes toutes les 5 secondes avec une marge de 3 secondes pour la livraison des événements. Sur trois rejeux S3 cadencés à 1 Hz dans FastAPI avec une base SQLite locale, le délai moyen entre le début de la fenêtre et la disponibilité de l’incident est de 18,00 s, avec un maximum de 18,14 s. Cette mesure couvre le moteur automatique sur entrées synthétiques. [Mesures de latence](../artifacts/latency.json)

![Métriques des modèles de détection et comparaison hors ligne](../artifacts/modeles-ia.png)

*Figure 6 — Évaluation synthétique de la baseline Isolation Forest et comparaison hors ligne avec Random Forest, XGBoost et l’autoencodeur LSTM.*

![Résultats des scénarios et mesure de latence dans Streamlit](../artifacts/resultats-scenarios.png)

*Figure 7 — Résultats par scénario, comparaison des branches de détection et délai moyen du rejeu cadencé.*

## Capture et export des preuves

Le script `deploy/export-pcap.ps1` exporte une capture passive bornée au trafic Modbus entre l’IHM et la station simulée. Le contrôle de la capture a vérifié les deux sens du flux et le port TCP 502. Le dossier S3 peut aussi être téléchargé en PDF depuis le SOC, avec ses scores, explications et 56 observations sources. [Contrôle de la capture](../artifacts/pcap-verification.json) · [Exemple de rapport S3](../artifacts/investigation-s3.pdf) · [Instructions d’export](../README.md#capturer-et-exporter-les-preuves)

## Périmètre validé et perspectives

- Le laboratoire de détection a été déployé et testé sous Docker. VMware est une variante facultative, documentée par le plan réseau et les fichiers Netplan et nftables. [Dossier VMware](../deploy/vmware/README.md)
- Le serveur Modbus et la logique de commande exécutés dans la démo sont en Python. Le programme IEC 61131-3 a été compilé avec STruC++ 1.0.0. Son raccordement à OpenPLC Runtime v4 constitue une extension du laboratoire. [Programme automate](../plc/water_control.st)
- Les modèles avancés ont été évalués hors ligne. Le service FastAPI utilise la baseline Isolation Forest. Les métriques décrivent les scénarios synthétiques du projet. L’étude compare les jeux externes et définit un protocole de validation. [Étude des datasets](datasets.md)
