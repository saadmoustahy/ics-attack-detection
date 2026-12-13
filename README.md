# Détection d’anomalies cyber-physiques ICS

Ce projet détecte les anomalies réseau et physiques d’un système de contrôle industriel simulé. Le laboratoire validé tourne sur Docker Desktop sous Windows. Il rapproche les échanges Modbus observés par Zeek et les mesures d’une station de traitement d’eau. Les trois VM Ubuntu et OpenPLC v4 décrits dans le [rapport d’architecture](Rapport_Architecture_ICS_Attack_Detection.pdf) constituent une variante de déploiement facultative. Sa configuration figure dans le [dossier VMware](deploy/vmware/README.md).

| Interface | Adresse locale |
| --- | --- |
| IHM Node-RED | [Station de traitement d’eau](http://127.0.0.1:1880/hmi) |
| SOC Streamlit | [Tableau de bord](http://127.0.0.1:8501) |
| FastAPI | [Documentation interactive](http://127.0.0.1:8080/docs) |

## Démarrer et vérifier

Depuis le dossier du projet, avec Docker Desktop démarré en mode Linux et Python 3.12 disponible.

```powershell
docker compose up -d --build
docker compose ps
```

Les services enregistrent l’historique dans un volume PostgreSQL. La passerelle écoute le segment ICS avec Zeek. Les trois interfaces utilisateur sont accessibles exclusivement en boucle locale depuis Windows. Le port 502 du procédé et le port de PostgreSQL restent internes aux réseaux Docker.

```powershell
# Créer l’environnement une fois si nécessaire.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Collecter les preuves d’une lecture réelle et vérifier S0 à S3.
.\.venv\Scripts\python.exe -m ics.verify_lab

# Arrêter les conteneurs avec conservation des volumes nommés.
docker compose down
```

## Capturer et exporter les preuves

- Avec le laboratoire et l’IHM en fonctionnement, exécuter `powershell -NoProfile -File .\deploy\export-pcap.ps1` depuis le dossier du projet. Le script crée un fichier `artifacts/modbus-lab-*.pcap`, lisible avec Wireshark. La capture passive dure jusqu’à 12 secondes et porte au plus sur 250 paquets des échanges Modbus entre Node-RED et la station virtuelle. Elle fonctionne sans VM supplémentaire.
- Dans Streamlit, ouvrir **Incidents**, sélectionner un dossier et cliquer sur **Ouvrir le rapport d’investigation (PDF)** pour l’afficher dans le navigateur ou sur **Télécharger le rapport d’investigation (PDF)** pour l’enregistrer. Le document contient la gravité, les scores, les facteurs explicatifs et les observations sources horodatées. La route FastAPI `GET /api/v1/incidents/{incident_id}/report.pdf` télécharge le PDF par défaut. Le paramètre `disposition=inline` l’affiche dans le navigateur. `ICS_BROWSER_API` permet de définir l’adresse de l’API accessible au navigateur si le port hôte change. [Exemple du scénario S3](artifacts/investigation-s3.pdf)

## Architecture exécutée

```mermaid
flowchart LR
  HMI[Node-RED / 10.10.20.30] -->|Lectures Modbus TCP| GW[Passerelle / Zeek]
  GW -->|Port 502| PLC[Procédé Python / 10.10.10.10]
  HMI -->|Mesures et états| API[FastAPI]
  GW -->|Journaux JSON| Z[Collecteur]
  Z --> API
  API --> IA[Isolation Forest et corrélation]
  IA --> DB[(PostgreSQL)]
  DB --> API
  API --> SOC[Streamlit]
```

| Donnée | Adresse / code de lecture | Échelle |
| --- | --- | --- |
| Niveau | IR0 / `04` | brut ÷ 10, en % |
| Pression | IR1 / `04` | brut ÷ 100, en bar |
| Débit | IR2 / `04` | brut ÷ 10, en L/s |
| Pompe, vanne, alarme | C0, C1, C2 / `01` | booléens |

Le procédé démarre la pompe au-dessous de 30 % et l’arrête à partir de 80 %. Une pression supérieure à 5 bar ou une mesure déclarée invalide active l’état sûr simulé. Le collecteur associe les observations au PLC virtuel `plc-water-01` et conserve le document Zeek d’origine. L’API conserve les secondes Unix en UTC, l’heure d’ingestion et l’identifiant de l’observation. Les identifiants déterministes rendent le rejeu idempotent.

| Branche | Caractéristiques de fenêtres de 10 secondes |
| --- | --- |
| Réseau | Requêtes, clients, fonctions distinctes, ratio hors lectures courantes, exceptions |
| Procédé | Amplitudes du niveau, de la pression et du débit, résidu du modèle de pression, mesures absentes et alarmes |

Chaque branche utilise Isolation Forest avec un seuil calibré sur des fenêtres normales distinctes de l’entraînement. L’écart à la référence nominale aide à interpréter chaque score. Le moteur associe les alertes du même actif à 20 secondes au plus avec un score composite minimal de 0,72. Le dossier expose les scores, les observations sources et leur chronologie.

## Reproduire l’évaluation

```powershell
.\.venv\Scripts\python.exe -m ics.models
.\.venv\Scripts\python.exe -m pip install -r requirements-advanced.txt
.\.venv\Scripts\python.exe -m ics.advanced
.\.venv\Scripts\python.exe -m ics.latency
```

Les évaluations et modèles sont enregistrés dans `artifacts/`. Random Forest et XGBoost sont comparés sur les mêmes variables réseau et les mêmes fenêtres de test. L’autoencodeur LSTM est évalué sur le procédé. Le service en ligne utilise les modèles Isolation Forest. La démo S0 à S3 utilise des événements annotés synthétiques, avec les sources `fixture` pour le réseau et `simulation` pour le procédé. Le flux de fonctionnement courant s’identifie par les sources `zeek` et `hmi`. L’[étude comparative des datasets](docs/datasets.md) décrit la portée de ces résultats et le protocole de validation externe.

[Rapport du projet en PDF](output/pdf/Rapport_du_projet_Detection_ICS.pdf) · [Rapport de réalisation et résultats](docs/resultats.md)
