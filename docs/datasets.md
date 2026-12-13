# Étude comparative des datasets industriels

Le projet a besoin de données pour trois tâches. La détection réseau exploite des transactions horodatées. La détection physique exploite des séries temporelles de capteurs et d’actionneurs. La corrélation exige que ces deux sources puissent être associées au même équipement et à la même période.

| Dataset | Données et étiquettes | Usage dans une évaluation ICS | Accès |
| --- | --- | --- | --- |
| **SWaT A1, décembre 2015** | Station de traitement de l’eau. Trafic réseau et mesures de 51 capteurs et actionneurs. Onze jours, dont sept en fonctionnement normal et quatre avec scénarios annotés. | Jeu externe le plus proche du laboratoire. Permet d’étudier les deux branches et d’évaluer leur corrélation après vérification de l’alignement temporel et de l’identification des équipements. | Demande à iTrust. [Fiche SWaT](https://www.sutd.edu.sg/itrust/itrust-labs/datasets/dataset-characteristics/swat/) |
| **WaDi A1, octobre 2017** | Banc de distribution d’eau et mesures de 123 capteurs et actionneurs. Seize jours, dont quatorze en fonctionnement normal. | Validation externe de la détection physique et de sa transférabilité vers un procédé hydraulique différent. Vérifier les fichiers réseau, les annotations et la couverture temporelle de l’édition reçue avant une évaluation hybride. | Demande à iTrust. [Fiche WaDi](https://www.sutd.edu.sg/itrust/itrust-labs/datasets/dataset-characteristics/wadi/) |
| **X-IIoTID** | Caractéristiques dérivées du trafic, de journaux, de ressources système et d’alertes, avec des étiquettes de comportements IIoT. | Comparaison externe pour la détection réseau. Sélectionner uniquement les variables disponibles à l’inférence. Les caractéristiques hôte et réseau ne permettent pas d’évaluer les séries hydrauliques du simulateur. | Modalités et fichiers indiqués par les auteurs. [Dépôt X-IIoTID](https://github.com/Alhawawreh/X-IIoTID) |
| **Laboratoire Docker du projet** | Vraies lectures Modbus entre les conteneurs, télémétrie simulée et fenêtres de rejeu annotées S0 à S3. | Démonstration reproductible des deux branches et du dossier d’incident. Les résultats expérimentaux du projet utilisent les fenêtres synthétiques. | [Fenêtres du rejeu de démonstration](../artifacts/dataset.jsonl) |

## Protocole pour une validation externe

1. Identifier l’édition exacte, les conditions d’accès, les horodatages et les colonnes réellement fournies. Pour SWaT et WaDi, passer par le [portail de demande iTrust](https://www.sutd.edu.sg/itrust/itrust-labs/datasets/).
2. Pour le procédé, contrôler les unités, les valeurs manquantes, les périodes d’arrêt et les échantillons dupliqués. Pour le réseau, vérifier la disponibilité des fonctions, des transactions et des adresses nécessaires avant de reconstruire les mêmes caractéristiques.
3. Découper les données par période et par épisode. Calculer les paramètres de prétraitement et régler les seuils sur les données d’entraînement ou de validation. Préserver une évaluation finale sur des périodes distinctes.
4. Évaluer la fusion seulement lorsque l’actif et le temps relient les deux flux. Pour X-IIoTID, écarter les champs d’étiquetage et les signaux issus d’un IDS préexistant si l’objectif est de mesurer la détection autonome par les seules caractéristiques réseau.

L’étude compare les sources et leurs usages. Aucun résultat externe sur SWaT, WaDi ou X-IIoTID n’est revendiqué. Les modèles publiés dans les résultats ont été évalués sur 90 fenêtres synthétiques de test issues du laboratoire.
