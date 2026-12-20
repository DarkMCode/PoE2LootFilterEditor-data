#!/usr/bin/env python3
# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
"""Récupère les prix PoE2 sur poe.ninja et écrit prices.json et l'historique des prix, lus par
PoE2LootFilterEditor.

Lancé toutes les heures par la tâche GitHub .github/workflows/update-prices.yml, qui se relance elle-même
une heure après le début de chaque lancement. Les prix ne sont demandés à poe.ninja qu'une fois par heure :
si l'historique horaire a déjà le point de l'heure en cours (lancement manuel en plus, par exemple), le
script s'arrête sans aucune requête.
poe.ninja ne reçoit ainsi qu'une série de requêtes par heure, quel que soit le nombre d'utilisateurs.

Format de prices.json (identique à celui que le logiciel enregistre dans user://prices.json) :
  {"format": 2, "fetched": temps Unix, "league": nom de la ligue,
   "items": {nom: valeur en Divine},
   "uniques": {base: valeur en Divine de l'unique le plus cher, hors corrompus},
   "unique_names": {base: [uniques]},
   "unique_prices": {unique: valeur en Divine, hors corrompus},
   "types": {nom d'objet ou d'unique: catégorie poe.ninja (Currency, Runes, UniqueWeapons…)},
   "previous": {"league", "items", "uniques", "unique_names", "unique_prices", "types"} : derniers prix de la
               ligue précédente, figés au changement de ligue. Le logiciel s'en sert pour un objet qui n'a pas
               encore de prix dans la nouvelle ligue.}

Historique, dans le même dossier que prices.json (ligue en cours seulement) :
  history.json : un point par jour (UTC), ajouté au premier passage de la journée, depuis le début de la ligue ;
  history_24h.json : un point par heure sur les dernières 24 heures.
  Format : {"format": 1, "league": nom de la ligue, "times": [temps Unix des points],
            "items": {nom: [valeur en Divine ou null, un par point]}, "uniques": {unique: [...]}}
Quand poe.ninja passe à une nouvelle ligue, les deux historiques repartent de zéro, et prices.json passe à la
nouvelle ligue même s'il y a encore très peu de prix (voir MIN_ITEMS).

Icônes des monnaies de prix (Divine, Exalted, Chaos), affichées par le logiciel à côté des prix :
  icons/<unité>.webp, copiées depuis les images de poe.ninja (téléchargées seulement si l'image a changé ;
  icons/icons.json garde l'adresse d'origine de chaque icône).

prices.json n'est réécrit que si les prix ont changé, l'historique que s'il a changé. En cas d'échec, rien
n'est écrit et le script s'arrête avec une erreur : les derniers fichiers publiés restent en place.

Utilisation : python3 scripts/fetch_prices.py prices.json
"""

import json
import os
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
# En dessous de ce nombre d'objets fixes, la réponse est jugée incomplète et rien n'est publié. Au changement
# de ligue, un seul objet suffit ; ensuite, tant que la ligue a peu de prix, il en faut au moins la moitié du
# nombre déjà publié (protection contre une réponse cassée de poe.ninja).
MIN_ITEMS = 50
HISTORY_FORMAT = 1
HISTORY_DAILY = "history.json"
HISTORY_HOURLY = "history_24h.json"
DAY = 86400
HOUR = 3600
# Chiffres significatifs gardés dans l'historique (fichier plus léger).
DIGITS = 4
# Monnaies de prix dont l'icône est publiée : {nom de l'objet : nom du fichier dans icons/}.
UNIT_ICONS = {"Divine Orb": "divine", "Exalted Orb": "exalted", "Chaos Orb": "chaos"}
ICONS_DIR = "icons"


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
def read_names(items, names: dict, images: dict | None = None) -> None:
    """Noms par identifiant, depuis une liste [{id, name, image}] ou un dictionnaire {id: {name}} ;
    images : {nom: adresse de l'image} des monnaies de UNIT_ICONS."""
    if isinstance(items, list):
        for it in items:
            if isinstance(it, dict):
                names[str(it.get("id", ""))] = str(it.get("name", ""))
                if images is not None and str(it.get("name", "")) in UNIT_ICONS and it.get("image"):
                    images[str(it["name"])] = str(it["image"])
    elif isinstance(items, dict):
        for k, v in items.items():
            names[str(k)] = str(v.get("name", "")) if isinstance(v, dict) else str(v)


def read_exchange(data: dict, raw_items: dict, state: dict, types: dict, category: str) -> None:
    """Échange de monnaie : les lignes n'ont pas de nom ; il vient de « items » et de « core.items »."""
    core = data.get("core") if isinstance(data.get("core"), dict) else {}
    if not state.get("primary"):
        state["primary"] = str(core.get("primary", ""))
    names: dict = {}
    images = state.setdefault("images", {})
    read_names(core.get("items", []), names, images)
    read_names(data.get("items", []), names, images)
    for line in data.get("lines", []):
        if not isinstance(line, dict):
            continue
        item_id = str(line.get("id", ""))
        name = names.get(item_id, "")
        if not name:
            continue
        raw_items[name] = float(line.get("primaryValue", 0.0) or 0.0)
        types.setdefault(name, category)
        if item_id == state["primary"]:
            raw_items[name] = 1.0


def read_uniques(data: dict, raw_uniques: dict, unique_names: dict, by_name: dict, types: dict, category: str) -> None:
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
        if name:
            by_name[name] = max(by_name.get(name, 0.0), value)
            types.setdefault(name, category)


def fetch(previous_league: str, previous_count: int) -> dict:
    """Ligue actuelle, puis chaque catégorie ; valeurs ramenées en Divine."""
    leagues = get("leagues")
    if not isinstance(leagues, list) or not leagues or not isinstance(leagues[0], dict):
        raise RuntimeError("liste des ligues illisible")
    league_id = str(leagues[0].get("id", ""))
    league_name = str(leagues[0].get("name", league_id))
    raw_items: dict = {}
    raw_uniques: dict = {}
    unique_names: dict = {}
    by_name: dict = {}
    types: dict = {}
    state: dict = {}
    for t in EXCHANGE_TYPES:
        time.sleep(PAUSE)
        data = get("exchange/current/overview", {"league": league_id, "type": t})
        if isinstance(data, dict):
            read_exchange(data, raw_items, state, types, t)
    for t in UNIQUE_TYPES:
        time.sleep(PAUSE)
        data = get("stash/current/item/overview", {"league": league_id, "type": t})
        if isinstance(data, dict):
            read_uniques(data, raw_uniques, unique_names, by_name, types, t)
    divine = raw_items.get(DIVINE, 0.0)
    if divine <= 0.0:
        raise RuntimeError("prix de la Divine Orb introuvable")
    # Nouvelle ligue : on la suit tout de suite, même avec très peu de prix.
    needed = min(MIN_ITEMS, max(1, previous_count // 2)) if league_name == previous_league else 1
    if len(raw_items) < needed:
        raise RuntimeError(f"réponse incomplète : {len(raw_items)} objets seulement")
    return {
        "format": FORMAT,
        "fetched": int(time.time()),
        "league": league_name,
        "items": {k: v / divine for k, v in sorted(raw_items.items())},
        "uniques": {k: v / divine for k, v in sorted(raw_uniques.items())},
        "unique_names": {k: unique_names[k] for k in sorted(unique_names)},
        "unique_prices": {k: v / divine for k, v in sorted(by_name.items())},
        "types": {k: types[k] for k in sorted(types)},
        "_images": dict(state.get("images", {})),
    }


def same_prices(a: dict, b: dict) -> bool:
    """Vrai si deux jeux de prix sont identiques (la date de récupération n'est pas comparée)."""
    keys = ("format", "league", "items", "uniques", "unique_names", "unique_prices", "types", "previous")
    return all(a.get(k) == b.get(k) for k in keys)


def read_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def write_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


def rounded(v: float) -> float:
    """Valeur arrondie à DIGITS chiffres significatifs."""
    return float(f"{v:.{DIGITS}g}") if v > 0 else 0.0


# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
def add_point(history, data: dict, when: int, replace_same: int, keep: int):
    """Ajoute à l'historique le point des prix « data » au temps « when ».
    replace_same : un point existant dans la même tranche (jour ou heure) est remplacé (0 = jamais, le point
    existant est gardé). keep : âge maximal des points gardés en secondes (0 = tous)."""
    if not isinstance(history, dict) or history.get("league") != data["league"] \
            or int(history.get("format", 0)) != HISTORY_FORMAT:
        history = {"format": HISTORY_FORMAT, "league": data["league"], "times": [], "items": {}, "uniques": {}}
    times: list = history["times"]
    slot = when - when % replace_same if replace_same else when
    if times and replace_same and times[-1] - times[-1] % replace_same == slot:
        index = len(times) - 1
        times[index] = slot
    else:
        times.append(slot)
        index = len(times) - 1
    for section, values in (("items", data["items"]), ("uniques", data["unique_prices"])):
        series: dict = history[section]
        for name, v in values.items():
            row = series.setdefault(name, [])
            row.extend([None] * (len(times) - len(row)))
            row[index] = rounded(v)
        for row in series.values():
            row.extend([None] * (len(times) - len(row)))
    if keep:
        cut = 0
        while cut < len(times) and times[cut] <= when - keep:
            cut += 1
        if cut:
            del times[:cut]
            for section in ("items", "uniques"):
                for name in list(history[section]):
                    row = history[section][name][cut:]
                    if any(v is not None for v in row):
                        history[section][name] = row
                    else:
                        del history[section][name]
    return history


def update_icons(folder: str, images: dict) -> None:
    """Copie dans icons/ l'image de chaque monnaie de prix, si elle manque ou si son adresse a changé.
    Un échec n'empêche pas la publication des prix (l'ancienne icône reste en place)."""
    icons_dir = os.path.join(folder, ICONS_DIR)
    os.makedirs(icons_dir, exist_ok=True)
    meta_path = os.path.join(icons_dir, "icons.json")
    meta = read_json(meta_path)
    if not isinstance(meta, dict):
        meta = {}
    changed = False
    for name, key in UNIT_ICONS.items():
        url = images.get(name, "")
        path = os.path.join(icons_dir, key + ".webp")
        if not url or (meta.get(key) == url and os.path.exists(path)):
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = resp.read()
            if len(body) < 100:
                raise RuntimeError("image vide")
            with open(path, "wb") as f:
                f.write(body)
            meta[key] = url
            changed = True
            print(f"Icône {key} enregistrée.")
        except Exception as e:  # noqa: BLE001
            print(f"Icône {key} non récupérée : {e}", file=sys.stderr)
    if changed:
        write_json(meta_path, meta)


def update_history(folder: str, data: dict) -> None:
    """Point du jour (s'il n'existe pas encore) et point de l'heure (remplacé dans la même heure)."""
    now = int(data["fetched"])
    daily_path = os.path.join(folder, HISTORY_DAILY)
    daily = read_json(daily_path)
    day = now - now % DAY
    fresh = not isinstance(daily, dict) or daily.get("league") != data["league"] \
        or int(daily.get("format", 0)) != HISTORY_FORMAT
    if fresh or not daily.get("times") or daily["times"][-1] < day:
        write_json(daily_path, add_point(daily, data, day, 0, 0))
        print(f"Historique quotidien : point du {time.strftime('%Y-%m-%d', time.gmtime(day))} ajouté.")
    hourly_path = os.path.join(folder, HISTORY_HOURLY)
    hourly = add_point(read_json(hourly_path), data, now, HOUR, DAY)
    write_json(hourly_path, hourly)


def fetched_this_hour(folder: str) -> bool:
    """Vrai si les prix ont déjà été récupérés pendant l'heure en cours (point de l'historique horaire)."""
    hourly = read_json(os.path.join(folder, HISTORY_HOURLY))
    if not isinstance(hourly, dict) or not hourly.get("times"):
        return False
    now = int(time.time())
    return int(hourly["times"][-1]) == now - now % HOUR


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "prices.json"
    if fetched_this_hour(os.path.dirname(os.path.abspath(path))):
        print("Prix déjà récupérés cette heure-ci : aucune requête envoyée à poe.ninja.")
        return 0
    previous = read_json(path)
    previous_league = str(previous.get("league", "")) if isinstance(previous, dict) else ""
    previous_count = len(previous.get("items", {})) if isinstance(previous, dict) else 0
    try:
        data = fetch(previous_league, previous_count)
    except Exception as e:  # noqa: BLE001 — tout échec laisse les derniers fichiers publiés en place
        print(f"Échec de la récupération des prix : {e}", file=sys.stderr)
        return 1
    if previous_league and data["league"] != previous_league:
        # Derniers prix de l'ancienne ligue, figés : prix de secours pour les objets pas encore cotés.
        data["previous"] = {k: previous.get(k, {}) for k in ("items", "uniques", "unique_names", "unique_prices", "types")}
        data["previous"]["league"] = previous_league
        print(f"Nouvelle ligue : {data['league']} (historique remis à zéro, prix de {previous_league} gardés en secours).")
    elif isinstance(previous, dict) and isinstance(previous.get("previous"), dict):
        data["previous"] = previous["previous"]
    folder = os.path.dirname(os.path.abspath(path))
    update_icons(folder, data.pop("_images", {}))
    update_history(folder, data)
    if isinstance(previous, dict) and same_prices(previous, data):
        print("Prix inchangés : prices.json non modifié.")
        return 0
    write_json(path, data)
    print(f"Prix enregistrés : {len(data['items'])} objets, {len(data['uniques'])} bases d'uniques ({data['league']}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# PoE2LootFilterEditor — © DarkMCode — www.darkmcode.com
