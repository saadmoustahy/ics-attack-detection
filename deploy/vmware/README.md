# Variante de déploiement VMware

Ce guide décrit une variante facultative du laboratoire de détection ICS, validé sous Docker. Les fichiers de ce répertoire définissent les interfaces Ubuntu et le filtrage de la passerelle. Les routes spécifiques relient les deux sous-réseaux du laboratoire.

| VM | CPU | RAM | Disque | Réseau Host-Only et MAC |
| --- | ---: | ---: | ---: | --- |
| ICS | 2 | 3 Go | 30 Go | ICS-LAN · `00:50:56:31:10:10` |
| Monitoring | 2 | 2 Go | 20 Go | ICS-LAN · `00:50:56:31:10:01`, SOC-LAN · `00:50:56:31:20:01` |
| IA/SOC | 4 | 5 Go | 50 Go | SOC-LAN · `00:50:56:31:20:30` |

Dans VMware Virtual Network Editor, créer les deux réseaux Host-Only avec les sous-réseaux `10.10.10.0/24` et `10.10.20.0/24`, DHCP désactivé. Si l’adaptateur Windows est attaché au réseau SOC-LAN, lui attribuer `10.10.20.254/24` pour conserver `10.10.20.1` pour la passerelle. Attacher les cartes des trois VM à leurs réseaux respectifs et appliquer le fichier Netplan correspondant dans `/etc/netplan/60-ics-lab.yaml`. Vérifier le routage depuis la console de chaque VM après `sudo netplan try`. Mettre les horloges en UTC et vérifier leur synchronisation avant tout scénario.

Sur la VM Monitoring, appliquer la table nftables fournie et activer `net.ipv4.ip_forward=1` dans `/etc/sysctl.d/80-ics-lab.conf`. Exécuter Zeek sur `ics0` avec `zeek -i ics0 -C LogAscii::use_json=T`. Le répertoire courant doit être celui que lit le collecteur. Le collecteur embarqué peut transmettre à `http://10.10.20.30:8080` depuis cette VM. [Guide d’installation Zeek](https://docs.zeek.org/en/current/install.html)

Sur la VM ICS, `sudo python3 -m ics.plant --bind 10.10.10.10 --port 502` permet de valider d’abord la lecture réseau avec le procédé Python. Le programme IEC 61131-3 est fourni dans `plc/water_control.st` et a été compilé avec STruC++ 1.0.0. Le raccordement des entrées capteurs et de la validité, la création du projet dans l’éditeur, le transfert au Runtime et la validation des adresses restent une étape d’intégration. [Intégration de l’éditeur OpenPLC v4](https://github.com/Autonomy-Logic/openplc-runtime/blob/main/docs/EDITOR_INTEGRATION.md)

Sur la VM IA/SOC, démarrer l’API avec une URL SQLAlchemy PostgreSQL dans `ICS_DATABASE_URL`. Générer le flow avec `node hmi/build.cjs` et lancer Node-RED avec `--settings hmi/settings.cjs hmi/flows.json`. Fournir `ICS_PLC_HOST=10.10.10.10`, `ICS_PLC_PORT=502` et `ICS_API=http://127.0.0.1:8080` au processus Node-RED. Le processus Streamlit se lance avec `streamlit run dashboard.py` et utilise la même variable `ICS_API`.

Le déploiement VMware doit faire l’objet de mesures propres. Les résultats produits sur Docker concernent l’architecture conteneurisée.
