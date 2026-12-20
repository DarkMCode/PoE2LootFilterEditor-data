# PoE2LootFilterEditor — données

Données utilisées par [PoE2LootFilterEditor](https://www.darkmcode.com). Le logiciel les télécharge depuis ce
dépôt : il n'interroge jamais poe.ninja ni RePoE directement.

| Fichier | Contenu | Source |
|---|---|---|
| `prices.json` | Prix des objets fixes et des uniques, en Divine Orb, avec leur catégorie. | [poe.ninja](https://poe.ninja) |
| `history.json` | Historique de la ligue en cours : un point par jour. Remis à zéro à chaque nouvelle ligue. | [poe.ninja](https://poe.ninja) |
| `history_24h.json` | Historique des dernières 24 heures : un point par heure. | [poe.ninja](https://poe.ninja) |
| `icons/` | Icônes de la Divine, de l'Exalted et de la Chaos, affichées à côté des prix. | [poe.ninja](https://poe.ninja) |
| `poe2_items.json` | Base d'objets : classes, types de base, niveaux, tailles, stats. | [RePoE](https://repoe-fork.github.io/poe2/) |
| `version.json` | Version et format de la base d'objets, lus par le logiciel pour savoir s'il doit la télécharger. | — |
| `renamed_items.json` | Objets renommés par les mises à jour du jeu : `{ancien nom: nouveau nom}`. Jamais vidée. | Comparaison des versions de la base |

- `scripts/fetch_prices.py` : récupération des prix et tenue de l'historique.
- `scripts/build_items.py` : conversion de RePoE et détection des objets renommés.
- `.github/workflows/update-prices.yml` : tâche GitHub des prix, toutes les heures. poe.ninja ne reçoit qu'une
  série de requêtes par heure, quel que soit le nombre d'utilisateurs.
- `.github/workflows/update-items.yml` : tâche GitHub de la base d'objets, toutes les heures. RePoE n'est
  téléchargé que lorsque sa version change.

Si poe.ninja ou RePoE changent de format, seuls les scripts sont à corriger : tous les utilisateurs en profitent
sans nouvelle version du logiciel.

Logiciel non officiel, non affilié à Grinding Gear Games.

© DarkMCode — www.darkmcode.com
