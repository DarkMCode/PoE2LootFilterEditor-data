# PoE2LootFilterEditor — données
 
Prix Path of Exile 2 utilisés par [PoE2LootFilterEditor](https://www.darkmcode.com) pour son filtre de base.
 
- `prices.json` : prix récupérés sur [poe.ninja](https://poe.ninja) toutes les heures et convertis en Divine Orb.
  Le fichier n'est mis à jour que lorsque les prix changent.
- `scripts/fetch_prices.py` : script de récupération.
- `.github/workflows/update-prices.yml` : tâche GitHub planifiée qui lance le script et publie le fichier.
 
Le logiciel télécharge `prices.json` depuis ce dépôt : il n'interroge jamais poe.ninja directement, et
poe.ninja ne reçoit qu'une série de requêtes par heure, quel que soit le nombre d'utilisateurs.
 
Données de prix : poe.ninja. Logiciel non officiel, non affilié à Grinding Gear Games.
 
© DarkMCode — www.darkmcode.com
