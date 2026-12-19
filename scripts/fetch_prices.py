#!/usr/bin/env python3
# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
"""Récupère les prix PoE2 sur poe.ninja et écrit prices.json, lu par PoE2LootFilterEditor.

Lancé toutes les heures par la tâche GitHub .github/workflows/update-prices.yml : une seule série de
requêtes vers poe.ninja, quel que soit le nombre d'utilisateurs du logiciel.

Format de prices.json (identique à celui que le logiciel enregistre dans user://prices.json) :
  {"format": 2, "fetched": temps Unix, "league": nom de la ligue,
   "items": {nom: valeur en Divine},
   "uniques": {base: valeur en Divine de l'unique le plus cher, hors corrompus},
   "unique_names": {base: [uniques]}}

Le fichier n'est réécrit que si les prix ont changé. En cas d'échec, rien n'est écrit et le script
s'arrête avec une erreur : le dernier prices.json publié reste en place.

Utilisation : python3 scripts/fetch_prices.py prices.json
"""

import json
import sys
import time
import urllib.parse
import urllib.request

API = "https://poe.ninja/poe2/api/economy/"
USER_AGENT = "PoE2LootFilterEditor-data/1.0 (+https://www.darkmcode.com; contact@darkmcode.com)"
FORMAT = 2
DIVINE = "Divine Orb"
# Catégories d'objets fixes (prix par échange de monnaie).
EXCHANGE_TYPES = ["Currency", "Fragments", "Abyss", "UncutGems", "LineageSupportGems", "Essences",
                  "SoulCores", "Idols", "Runes", "Ritual", "Expedition", "Delirium", "Breach", "Verisium",
                  "Forgemarks"]
# Catégories d'uniques.
UNIQUE_TYPES = ["UniqueWeapons", "UniqueArmours", "UniqueAccessories", "UniqueFlasks", "UniqueCharms",
                "UniqueJewels", "UniqueSanctumRelics", "UniqueTablets"]
# Pause entre deux requêtes, par politesse envers poe.ninja.
PAUSE = 1.0
# En dessous de ce nombre d'objets fixes, la réponse est jugée incomplète et rien n'est publié.
MIN_ITEMS = 50


def get(path: str, params: dict | None = None):
    """Requête GET sur l'API poe.ninja, réponse JSON."""
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        if resp.status != 200:
            raise RuntimeError(f"réponse {resp.status} pour {url}")
        return json.loads(resp.read().decode("utf-8"))


# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
def read_names(items, names: dict) -> None:
    """Noms par identifiant, depuis une liste [{id, name}] ou un dictionnaire {id: {name}}."""
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict):
                names[str(it.get("id", ""))] = str(it.get("name", ""))
    elif isinstance(items, dict):
        for k, v in items.items():
            names[str(k)] = str(v.get("name", "")) if isinstance(v, dict) else str(v)


def read_exchange(data: dict, raw_items: dict, state: dict) -> None:
    """Échange de monnaie : les lignes n'ont pas de nom ; il vient de « items » et de « core.items »."""
    core = data.get("core") if isinstance(data.get("core"), dict) else {}
    if not state.get("primary"):
        state["primary"] = str(core.get("primary", ""))
    names: dict = {}
    read_names(core.get("items", []), names)
    read_names(data.get("items", []), names)
    for line in data.get("lines", []):
        if not isinstance(line, dict):
            continue
        item_id = str(line.get("id", ""))
        name = names.get(item_id, "")
        if not name:
            continue
        raw_items[name] = float(line.get("primaryValue", 0.0) or 0.0)
        if item_id == state["primary"]:
            raw_items[name] = 1.0


def read_uniques(data: dict, raw_uniques: dict, unique_names: dict) -> None:
    """Uniques : une base garde le prix de son unique le plus cher (hors corrompus)."""
    for line in data.get("lines", []):
        if not isinstance(line, dict) or line.get("corrupted", False):
            continue
        base = str(line.get("baseType", ""))
        if not base:
            continue
        value = float(line.get("primaryValue", 0.0) or 0.0)
        raw_uniques[base] = max(raw_uniques.get(base, 0.0), value)
        name = str(line.get("name", ""))
        names = unique_names.setdefault(base, [])
        if name and name not in names:
            names.append(name)


def fetch() -> dict:
    """Ligue actuelle, puis chaque catégorie ; valeurs ramenées en Divine."""
    leagues = get("leagues")
    if not isinstance(leagues, list) or not leagues or not isinstance(leagues[0], dict):
        raise RuntimeError("liste des ligues illisible")
    league_id = str(leagues[0].get("id", ""))
    league_name = str(leagues[0].get("name", league_id))
    raw_items: dict = {}
    raw_uniques: dict = {}
    unique_names: dict = {}
    state: dict = {}
    for t in EXCHANGE_TYPES:
        time.sleep(PAUSE)
        data = get("exchange/current/overview", {"league": league_id, "type": t})
        if isinstance(data, dict):
            read_exchange(data, raw_items, state)
    for t in UNIQUE_TYPES:
        time.sleep(PAUSE)
        data = get("stash/current/item/overview", {"league": league_id, "type": t})
        if isinstance(data, dict):
            read_uniques(data, raw_uniques, unique_names)
    divine = raw_items.get(DIVINE, 0.0)
    if divine <= 0.0:
        raise RuntimeError("prix de la Divine Orb introuvable")
    if len(raw_items) < MIN_ITEMS:
        raise RuntimeError(f"réponse incomplète : {len(raw_items)} objets seulement")
    return {
        "format": FORMAT,
        "fetched": int(time.time()),
        "league": league_name,
        "items": {k: v / divine for k, v in sorted(raw_items.items())},
        "uniques": {k: v / divine for k, v in sorted(raw_uniques.items())},
        "unique_names": {k: unique_names[k] for k in sorted(unique_names)},
    }


def same_prices(a: dict, b: dict) -> bool:
    """Vrai si deux jeux de prix sont identiques (la date de récupération n'est pas comparée)."""
    keys = ("format", "league", "items", "uniques", "unique_names")
    return all(a.get(k) == b.get(k) for k in keys)


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "prices.json"
    try:
        data = fetch()
    except Exception as e:  # noqa: BLE001 — tout échec laisse le dernier fichier publié en place
        print(f"Échec de la récupération des prix : {e}", file=sys.stderr)
        return 1
    try:
        with open(path, encoding="utf-8") as f:
            if same_prices(json.load(f), data):
                print("Prix inchangés : fichier non modifié.")
                return 0
    except (OSError, ValueError):
        pass
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Prix enregistrés : {len(data['items'])} objets, {len(data['uniques'])} bases d'uniques ({data['league']}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
